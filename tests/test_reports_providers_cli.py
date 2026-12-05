import json
from types import SimpleNamespace

import pytest
from reports_fixtures import make_bundle, make_cases, make_drift, make_engine_alerts, make_labs

import build_report
from reports import cli
from reports.facts import build_fact_table
from reports.providers import (
    AnthropicProvider,
    OpenAICompatibleProvider,
    ProviderError,
    TemplateProvider,
    make_provider,
)
from reports.render import PdfFontError, to_pdf
from reports.writer import generate_report


# ------------------------------------------------------------------------------------------ providers (fake SDK clients)
class FakeAnthropic:
    def __init__(self, text="OUT", raises=None):
        self.calls, self._text, self._raises = [], text, raises
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        if self._raises:
            raise self._raises
        return SimpleNamespace(content=[SimpleNamespace(type="thinking", text="no"), SimpleNamespace(type="text", text=self._text),
                                        SimpleNamespace(type="text", text="!")])


class FakeOpenAI:
    def __init__(self, text="OUT"):
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))
        self._text = text

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self._text))])


def test_anthropic_adapter_builds_messages_request_and_joins_text_blocks():
    client = FakeAnthropic("hello")
    p = AnthropicProvider("claude-x", client=client)
    assert p.complete("SYS", "USER") == "hello!"
    call = client.calls[0]
    assert call["model"] == "claude-x" and call["system"] == "SYS" and call["temperature"] == 0
    assert call["messages"] == [{"role": "user", "content": "USER"}] and p.data_leaves_host is True


def test_anthropic_adapter_wraps_sdk_errors_without_leaking_details():
    p = AnthropicProvider("m", client=FakeAnthropic(raises=RuntimeError("secret-key-sk-123 bad")))
    with pytest.raises(ProviderError) as exc:
        p.complete("s", "u")
    assert "sk-123" not in str(exc.value)


def test_anthropic_requires_key_from_env(monkeypatch):
    pytest.importorskip("anthropic")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ProviderError, match="ANTHROPIC_API_KEY"):
        AnthropicProvider("m").complete("s", "u")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    client = AnthropicProvider("m")._get_client()  # real SDK object, constructed offline
    assert type(client).__name__ == "Anthropic"


def test_anthropic_model_default_and_env(monkeypatch):
    monkeypatch.setenv("MQ_REPORT_ANTHROPIC_MODEL", "from-env")
    assert AnthropicProvider().model == "from-env"
    assert AnthropicProvider("explicit").model == "explicit"


def test_openai_compatible_adapter_and_residency_flag(monkeypatch):
    client = FakeOpenAI("hi")
    p = OpenAICompatibleProvider("qwen", "http://localhost:8000/v1", client=client)
    assert p.complete("SYS", "USER") == "hi"
    call = client.calls[0]
    assert call["model"] == "qwen" and call["temperature"] == 0
    assert call["messages"] == [{"role": "system", "content": "SYS"}, {"role": "user", "content": "USER"}]
    assert p.data_leaves_host is False
    assert OpenAICompatibleProvider("m", "http://127.0.0.1:11434/v1", client=client).data_leaves_host is False
    assert OpenAICompatibleProvider("m", "https://llm.example.com/v1", client=client).data_leaves_host is True
    monkeypatch.delenv("MQ_REPORT_OPENAI_BASE_URL", raising=False)
    assert OpenAICompatibleProvider("m").base_url.startswith("http://localhost")  # local by default


def test_openai_compatible_needs_model_and_builds_real_client_offline(monkeypatch):
    pytest.importorskip("openai")
    monkeypatch.delenv("MQ_REPORT_OPENAI_MODEL", raising=False)
    with pytest.raises(ProviderError, match="model"):
        OpenAICompatibleProvider(base_url="http://localhost:1/v1").complete("s", "u")
    monkeypatch.setenv("MQ_REPORT_OPENAI_API_KEY", "k")
    client = OpenAICompatibleProvider("m", "http://localhost:1/v1")._get_client()
    assert type(client).__name__ == "OpenAI"


def test_unreachable_endpoint_falls_back_to_template():
    t = build_fact_table(make_bundle(), review_cases=make_cases(make_bundle()))
    p = OpenAICompatibleProvider("m", "http://127.0.0.1:9/v1", timeout=1.0)
    rep = generate_report("manager", t, provider=p)
    assert rep.provenance["mode"] == "template_fallback" and "provider_error" in rep.provenance["fallback_reason"]


def test_make_provider():
    assert isinstance(make_provider("template"), TemplateProvider)
    assert make_provider("anthropic", model="m").model == "m"
    assert make_provider("openai-compatible", model="m", base_url="http://x/v1").base_url == "http://x/v1"
    with pytest.raises(ValueError):
        make_provider("nope")


# ------------------------------------------------------------------------------------------ CLI / PDF
@pytest.fixture()
def files(tmp_path):
    b = make_bundle()
    paths = {"bundle": tmp_path / "bundle.json", "cases": tmp_path / "cases.json", "labs": tmp_path / "labs.json",
             "drift": tmp_path / "drift.json"}
    paths["bundle"].write_text(json.dumps(b))
    paths["cases"].write_text(json.dumps(make_cases(b)))
    paths["labs"].write_text(json.dumps(make_labs(b)))
    paths["drift"].write_text(json.dumps(make_drift()))
    alerts = tmp_path / "alerts.csv"
    import csv

    rows = make_engine_alerts()
    with alerts.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    paths["alerts"] = alerts
    return paths


def run(args):
    return cli.main([str(a) for a in args])


def test_cli_monthly_writes_markdown_and_pdf(files, tmp_path, capsys):
    out = tmp_path / "out"
    rc = run(["--bundle", files["bundle"], "--type", "monthly", "--cases", files["cases"], "--lab-results", files["labs"],
              "--drift", files["drift"], "--output-dir", out])
    assert rc == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["mode"] == "template" and summary["review_status"] == "source"
    md = (out / "monthly_en.md").read_text(encoding="utf-8")
    assert md.startswith("# Monthly union quality report - 2026-04") and "+0.31" in md
    assert (out / "monthly_en.pdf").read_bytes().startswith(b"%PDF")


def test_cli_case_farmer_manager_all_languages(files, tmp_path, capsys):
    out = tmp_path / "out"
    base = ["--bundle", files["bundle"], "--cases", files["cases"], "--alerts", files["alerts"], "--output-dir", out]
    assert run(base + ["--type", "case", "--lab-results", files["labs"]]) == 0
    assert run(base + ["--type", "manager", "--lang", "gu"]) == 0
    assert run(base + ["--type", "farmer", "--lang", "hi", "--farmer-id", "F009", "--contact", "समिति कार्यालय"]) == 0
    capsys.readouterr()
    assert (out / "case_en.md").exists() and (out / "case_en.pdf").exists()
    farmer = (out / "farmer_hi.md").read_text(encoding="utf-8")
    assert "F009" in farmer and "समिति कार्यालय" in farmer and "मशीन द्वारा तैयार" in farmer
    assert not (out / "farmer_hi.pdf").exists()  # no PDF by default for farmer notices
    txt = (out / "farmer_hi.txt").read_text(encoding="utf-8")
    assert txt.startswith("प्रिय") and "F009" in txt and "Appendix" not in txt  # send-ready message only


def test_cli_stdout_and_errors(files, capsys):
    assert run(["--bundle", files["bundle"], "--type", "manager", "--stdout"]) == 0
    assert capsys.readouterr().out.startswith("# Union quality update")
    assert run(["--type", "farmer", "--alerts", files["alerts"], "--stdout", "--farmer-id", "NOPE"]) == 2
    assert run(["--type", "monthly", "--lang", "hi", "--bundle", files["bundle"], "--stdout"]) == 2
    assert run(["--type", "monthly"]) == 2
    assert run(["--type", "farmer", "--bundle", files["bundle"], "--stdout"]) == 2
    err = capsys.readouterr().err
    assert "no alert for farmer NOPE" in err and "English only" in err


def test_cli_pdf_for_hindi_without_font_reports_clearly_and_keeps_markdown(files, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("reports.render.find_font", lambda lang, explicit=None: None)
    out = tmp_path / "o"
    rc = run(["--type", "farmer", "--lang", "hi", "--alerts", files["alerts"], "--output-dir", out, "--format", "md,pdf"])
    assert rc == 3 and (out / "farmer_hi.md").exists() and not (out / "farmer_hi.pdf").exists()
    assert "MQ_REPORT_FONT_HI" in capsys.readouterr().err


def test_pdf_with_unicode_font_renders_hindi(tmp_path, monkeypatch):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    from pathlib import Path

    if not Path(font).is_file():
        pytest.skip("no TrueType font available")
    t = build_fact_table(make_bundle(), farmer_alerts=make_engine_alerts())
    rep = generate_report("farmer", t, lang="hi", subject=t.alerts[0])
    out = to_pdf(rep, tmp_path / "f.pdf", font_path=font)  # DejaVu lacks Devanagari glyphs; we only test the plumbing
    assert out.read_bytes().startswith(b"%PDF")
    monkeypatch.setattr("reports.render.find_font", lambda lang, explicit=None: None)
    with pytest.raises(PdfFontError):
        to_pdf(rep, tmp_path / "g.pdf")


def test_build_report_entry_point_delegates_only_for_new_flags(files, tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        build_report.main(["--bundle", str(files["bundle"]), "--type", "manager", "--stdout"])
    assert exc.value.code == 0 and "Union quality update" in capsys.readouterr().out


def test_cli_markdown_is_reproducible(files, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        run(["--bundle", files["bundle"], "--type", "monthly", "--cases", files["cases"], "--output-dir", d, "--format", "md"])
    assert (a / "monthly_en.md").read_bytes() == (b / "monthly_en.md").read_bytes()


def test_cli_default_output_dir_is_the_git_ignored_out_reports(files, tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert run(["--bundle", files["bundle"], "--type", "manager"]) == 0
    capsys.readouterr()
    assert (tmp_path / "out" / "reports" / "manager_en.md").is_file()
    assert not (tmp_path / "manager_en.md").exists()


def test_gitignore_tracks_only_the_root_reports_package():
    import shutil
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    if not shutil.which("git") or not (root / ".git").exists():
        pytest.skip("not a git checkout")

    def ignored(p):
        return subprocess.run(["git", "check-ignore", "-q", p], cwd=root).returncode == 0

    assert not ignored("reports/new_module.py") and not ignored("reports/__init__.py")
    for generated in ("reports/monthly_en.md", "reports/monthly_en.pdf", "reports/sub/x.md", "out/reports/monthly_en.md",
                      "apps/reports/x.md"):
        assert ignored(generated), generated
