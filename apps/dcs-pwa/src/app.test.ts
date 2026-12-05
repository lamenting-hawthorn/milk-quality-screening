import "fake-indexeddb/auto";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.stubGlobal("navigator", { onLine: true });

import { parseAmcuCsv } from "./csv";
import * as db from "./db";
import { localeKeys } from "./i18n";
import { MAX_CHARS, renderReceipt } from "./receipt";
import { proposalToForm, ReviewGate, type ExtractionResp } from "./scan";
import { _resetSyncForTests, getStatus, requeueRecord, requeueRetryable, syncNow } from "./sync";
import type { CollectionRec } from "./types";
import { backoffMs, uuid } from "./util";

describe("receipt text", () => {
  it("stays within 160 characters in every language, even with long names", () => {
    for (const lang of ["en", "hi", "gu"] as const) {
      for (const name of ["Ram", "Bhikhabhai Chaudhari Ramanbhai Patel Senior Farmer Extra Long Name Here", "ભીખાભાઈ ચૌધરી રમણભાઈ પટેલ ખૂબ લાંબુ નામ અહીં"]) {
        const t = renderReceipt({ lang, name, day: "2026-11-02", shift: "PM", quantity_l: 123.4, fat_pct: 4.25, snf_pct: 8.55, amount_inr: 12345.6 });
        expect([...t].length).toBeLessThanOrEqual(MAX_CHARS);
        expect(t).toContain("123.4");
      }
    }
  });
  it("renders the same text as the API for a reference case", () => {
    // Reference produced by apps/api/dcs_api/receipts.py (see test_api.py receipt tests).
    const t = renderReceipt({ lang: "en", name: "Farmer 001", day: "2026-11-02", shift: "AM", quantity_l: 7.5, fat_pct: 4.3, snf_pct: 8.6, amount_inr: 300 });
    expect(t).toBe("02/11 Morning: Farmer 001, Milk 7.5 L, Fat 4.3%, SNF 8.6%, Amount Rs 300. Thank you.");
  });
});

describe("i18n", () => {
  it("has identical keys in en, hi and gu", () => {
    const en = localeKeys("en").sort();
    expect(localeKeys("hi").sort()).toEqual(en);
    expect(localeKeys("gu").sort()).toEqual(en);
  });
});

describe("AMCU csv import", () => {
  it("maps aliased columns, skips bad rows with line numbers", () => {
    const r = parseAmcuCsv("Member Code,Qty,Fat %,SNF %,CLR,Amount\n001,5.5,4.2,8.5,27.5,210\n002,0,4.2,8.5,27.5,\n003,6,4,8.4,27,150\n");
    expect(r.rows.map((x) => x.farmer_code)).toEqual(["001", "003"]);
    expect(r.errors).toEqual([{ line: 3, message: "quantity out of range" }]);
  });
  it("reports missing required columns", () => {
    expect(parseAmcuCsv("a,b\n1,2").errors[0].message).toMatch(/Missing column/);
  });
  it("handles semicolon delimiters and decimal commas", () => {
    expect(parseAmcuCsv("farmer;qty;fat;snf;clr\n7;4,5;4,1;8,5;27\n").rows[0].quantity_l).toBe(4.5);
  });
});

describe("backoff", () => {
  it("grows exponentially, is jittered and capped", () => {
    expect(backoffMs(1, () => 0.5)).toBe(5000);
    expect(backoffMs(2, () => 0.5)).toBe(10000);
    expect(backoffMs(20, () => 0.5)).toBe(300000);
    expect(backoffMs(3, () => 0)).toBeLessThan(backoffMs(3, () => 1));
  });
});

const rec = (seq: number): CollectionRec => ({
  id: uuid(), device_seq: seq, farmer_code: "001", shift: "AM", collected_at: "2026-11-02T06:00:00+05:30", day: "2026-11-02",
  quantity_l: 5, fat_pct: 4.2, snf_pct: 8.5, clr: 27.5, amount_inr: null, source: "manual", sync: "pending", attempts: 0,
});

describe("sync queue", () => {
  beforeEach(async () => {
    _resetSyncForTests();
    await db.kvSet("apiKey", "test-key");
    await db.kvSet("apiUrl", "http://api.test");
    for (const r of await db.records.all()) await db.records.put({ ...r, sync: "synced" });
    await db.records.put({ ...rec(9999), sync: "synced" }); // keep store non-empty
  });

  it("keeps records pending on network failure, backs off, then drains and is idempotent on retry", async () => {
    const a = rec(1), b = rec(0);
    await db.records.put(a); await db.records.put(b);

    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await syncNow();
    expect((await db.records.all()).filter((r) => r.sync === "pending")).toHaveLength(2);
    expect(getStatus().nextRetryAt).not.toBeNull();
    expect(getStatus().lastError).toMatch(/Network/);

    const sent: string[][] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/v1/collections/batch")) {
        const recs = JSON.parse(init.body as string).records as { id: string; device_seq: number }[];
        sent.push(recs.map((r) => String(r.device_seq)));
        return new Response(JSON.stringify({ results: recs.map((r) => ({ id: r.id, status: r.device_seq === 1 ? "duplicate" : "created" })) }), { status: 200 });
      }
      return new Response("[]", { status: 200 }); // farmers / alerts pull
    }));
    await syncNow();
    expect(sent).toEqual([["0", "1"]]); // sent in device order
    expect((await db.records.all()).filter((r) => r.sync === "pending")).toHaveLength(0);
    expect(getStatus().lastOkAt).not.toBeNull();
  });

  it("marks server rejections as terminal instead of retrying forever", async () => {
    const r = rec(5);
    await db.records.put(r);
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/v1/collections/batch")) {
        const recs = JSON.parse(init.body as string).records as { id: string }[];
        return new Response(JSON.stringify({ results: recs.map((x) => ({ id: x.id, status: "rejected", error: "unknown_farmer" })) }), { status: 200 });
      }
      return new Response("[]", { status: 200 });
    }));
    await syncNow();
    const stored = (await db.records.all()).find((x) => x.id === r.id)!;
    expect(stored.sync).toBe("rejected");
    expect(stored.error).toBe("unknown_farmer");
    expect(getStatus().failed).toBeGreaterThan(0);
  });

  it("re-queues unknown_farmer rejections after the farmer list pull and sends them again", async () => {
    await db.farmers.replace([]);
    const r = rec(20); r.farmer_code = "042";
    await db.records.put(r);
    let farmerKnown = false;
    const batches: string[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/v1/collections/batch")) {
        const recs = JSON.parse(init.body as string).records as { id: string }[];
        batches.push(...recs.map((x) => x.id));
        const results = recs.map((x) => farmerKnown
          ? { id: x.id, status: "created" }
          : { id: x.id, status: "rejected", error: "unknown_farmer", retryable: true });
        return new Response(JSON.stringify({ results }), { status: 200 });
      }
      if (url.endsWith("/v1/farmers")) {
        return new Response(JSON.stringify(farmerKnown ? [{ id: "f", code: "042", name: "A", phone: null, language: "en", notify_consent: false }] : []), { status: 200 });
      }
      return new Response("[]", { status: 200 });
    }));
    await syncNow();
    let stored = (await db.records.all()).find((x) => x.id === r.id)!;
    expect(stored.sync).toBe("rejected");
    expect(stored.retryable).toBe(true);
    expect(await requeueRetryable()).toBe(0); // farmer still unknown: no retry loop

    farmerKnown = true; // the farmer arrives with the next pull; same sync run retries once
    await syncNow();
    stored = (await db.records.all()).find((x) => x.id === r.id)!;
    expect(stored.sync).toBe("synced");
    expect(batches.filter((id) => id === r.id)).toHaveLength(2);
  });

  it("manual re-queue puts a rejected record back to pending", async () => {
    const r = { ...rec(21), sync: "rejected" as const, error: "device_seq already used", attempts: 1 };
    await db.records.put(r);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await requeueRecord(r.id);
    const stored = (await db.records.all()).find((x) => x.id === r.id)!;
    expect(stored.sync).toBe("pending");
    expect(stored.error).toBeUndefined();
  });
});

describe("device_seq recovery", () => {
  beforeEach(async () => {
    _resetSyncForTests();
    await db.kvSet("apiKey", "test-key");
    await db.kvSet("apiUrl", "http://api.test");
    await db.kvDelete("device_seq");
  });
  const serverMax = (max: number | null) =>
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      new Response(url.endsWith("/v1/device/seq") ? JSON.stringify({ device_id: "d", max_device_seq: max }) : "[]", { status: 200 })));

  it("seeds an empty counter from the server's max accepted seq", async () => {
    serverMax(41);
    expect(await db.nextSeq()).toBe(42);
    expect(await db.nextSeq()).toBe(43);
  });

  it("starts at 0 for a brand-new device and when offline, and never lowers an existing counter", async () => {
    serverMax(null);
    expect(await db.nextSeq()).toBe(0);
    await db.kvDelete("device_seq");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    expect(await db.nextSeq()).toBe(0);
    serverMax(3); // counter exists (0): sync-time reconcile raises it, but a lower server value never lowers it
    await db.raiseSeq(3);
    await db.raiseSeq(1);
    expect(await db.nextSeq()).toBe(4);
  });

  it("a sync run raises a stale counter to the server's max", async () => {
    await db.kvSet("device_seq", 2);
    serverMax(10);
    await syncNow();
    expect(await db.nextSeq()).toBe(11);
  });
});

describe("scan slip: proposal to form", () => {
  const f = (value: string | number | null, status: "ok" | "review" | "missing" = "ok") => ({ value, confidence: 0.9, status, issues: [] as string[] });
  const resp = (fields: ExtractionResp["fields"]): ExtractionResp =>
    ({ status: "proposed", requires_confirmation: true, doc_type: "receipt", proposed: {}, fields, warnings: [] });

  it("pre-fills values and flags everything that is not clean", () => {
    const form = proposalToForm(resp({
      farmer_id: f("001"), date: f("2026-11-12"), shift: f("PM"), quantity_l: f(12.5), fat_pct: f(14.2, "review"),
      snf_pct: f(8.6), clr: f(null, "missing"), amount_inr: f(481.25),
    }));
    expect(form).toMatchObject({ code: "001", qty: "12.5", fat: "14.2", snf: "8.6", clr: "", amt: "481.25", shift: "PM", slipDate: "2026-11-12" });
    expect([...form.unchecked].sort()).toEqual(["clr", "fat"]);
  });
  it("never marks a proposal as confirmed and leaves unread fields blank", () => {
    const form = proposalToForm(resp({ farmer_id: f(null, "missing") }));
    expect(form.code).toBe("");
    expect(form.shift).toBeNull();
    expect(form.unchecked.has("code")).toBe(true);
    expect(form.unchecked.has("qty")).toBe(true); // absent field => still needs a person
  });
  it("ignores an unknown shift value instead of guessing", () => {
    expect(proposalToForm(resp({ shift: f("X") })).shift).toBeNull();
  });
});

describe("scan slip: per-field confirmation gate", () => {
  it("blocks Save for as long as any flagged field is pending, however many times Save is tapped", () => {
    const g = new ReviewGate();
    g.load(["fat", "clr"]);
    for (let i = 0; i < 5; i++) expect(g.evaluate(false)).toBe("unchecked"); // no second-tap shortcut
    expect(g.pending(["code", "qty", "fat", "snf", "clr"])).toEqual(["fat", "clr"]);
  });
  it("needs each field confirmed or edited individually", () => {
    const g = new ReviewGate();
    g.load(["fat", "clr", "snf"]);
    expect(g.confirm("fat")).toBe(true);
    expect(g.evaluate(false)).toBe("unchecked");
    g.edit("clr"); // typing a new value counts as having looked at it
    expect(g.pending()).toEqual(["snf"]);
    expect(g.confirm("qty")).toBe(false); // confirming an unflagged field does nothing
    expect(g.evaluate(false)).toBe("unchecked");
    g.confirm("snf");
    expect(g.evaluate(false)).toBe("ok");
  });
  it("keeps the out-of-range warning separate: one deliberate second tap, and any edit asks again", () => {
    const g = new ReviewGate();
    g.load(["fat"]);
    expect(g.evaluate(true)).toBe("unchecked"); // the unchecked warning comes first and does not use up the range ask
    g.confirm("fat");
    expect(g.evaluate(true)).toBe("range");
    expect(g.evaluate(true)).toBe("ok");
    g.edit("snf");
    expect(g.evaluate(true)).toBe("range");
    expect(g.evaluate(false)).toBe("ok");
  });
  it("a new proposal replaces pending state, and reset clears it after a save", () => {
    const g = new ReviewGate();
    g.load(["fat"]);
    g.load(["code"]);
    expect(g.pending()).toEqual(["code"]);
    g.reset();
    expect(g.evaluate(false)).toBe("ok");
  });
  it("has confirm-button and warning strings in every language", () => {
    for (const k of ["scan.confirm", "scan.unchecked", "scan.done"]) expect(localeKeys("hi")).toContain(k);
  });
});
