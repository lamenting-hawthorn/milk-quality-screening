// Types for the API. The shapes come from schema.d.ts, which is generated from the OpenAPI schema of apps/api
// ("npm run gen:api"). This file only gives them short names and narrows the two open-ended objects.
import type { components } from './schema'

type S = components['schemas']

export type Role = S['MeOut']['role']
export type Me = S['MeOut']

export type AlertStatus = S['AlertOut']['status']
export type AlertAction = S['ActionIn']['action']
export type Resolution = NonNullable<S['ActionIn']['resolution']>
export type Severity = S['AlertOut']['severity']
export type NextAction = S['DecisionLayerOut']['next_action']
export type DecisionLayer = S['DecisionLayerOut']
export type AlertEventOut = S['AlertEventOut']

/** The keys that the scorer writes into `details`. The API types the object as open, so these are optional. */
export interface AlertDetails {
  reason_codes?: string[]
  fat_vs_usual?: number
  snf_vs_usual?: number
  clr_vs_usual?: number
  volume_vs_usual?: number
  cold_start?: boolean
  society_shift_day?: boolean
  action?: string
  [key: string]: unknown
}
export type Alert = Omit<S['AlertOut'], 'details'> & { details: AlertDetails }

export type CollectionRecord = S['CollectionOut']
export type ProposedReading = S['ProposedReadingOut']
export type RapidTest = S['RapidTestOut']
export type Sample = S['SampleOut']
export type LabResult = S['LabResultOut']
export type LabResultIn = S['LabResultIn']
export type LabOutcome = LabResult['outcome']
export type AuditEntry = S['AuditOut']
export type ChainReport = S['ChainReportOut']
export type FarmerRef = S['FarmerCodeOut']
export type FarmerIn = S['FarmerIn']
export type Farmer = S['FarmerOut']
export type Receipt = S['ReceiptOut']
export type Health = S['HealthOut']

export type ReportOut = S['ReportOut']
export type FactUsed = S['FactUsedOut']

export type Overview = S['OverviewOut']
export type DayCases = S['DayCases']
export type AttentionItem = S['AttentionItem']
export type Societies = S['SocietiesOut']
export type SocietyRow = S['SocietyOut']
export type MilkClass = NonNullable<SocietyRow['milk_class']>
export type DeviceRow = S['DeviceOut']
export type Drift = S['DriftOut']
export type DriftUnit = S['DriftUnitOut']
export type ReferenceReading = S['ReferenceReadingOut']
export type ReferenceReadingIn = S['ReferenceReadingIn']

export type RunSummary = S['RunSummary']
export type RunDetail = S['RunDetail']
export type RunCase = S['RunCase']
export type RouteRow = S['RouteRow']
export type RunStatus = RunSummary['status']

export type Extraction = S['ExtractionOut']
export type ExtractionField = S['VisionField']
export type DocType = S['Body_propose_extraction_v1_extractions_post']['doc_type']
