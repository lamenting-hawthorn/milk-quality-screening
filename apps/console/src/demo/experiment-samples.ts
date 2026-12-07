// Synthetic outputs in the format of the experiment tools. Used by the "Load sample outputs" button.
const classes = ['cow', 'mixed', 'buffalo']
const m1Rows: string[] = ['kind,scenario,level,class,n,events,rate,ci_low,ci_high']
const detection: Record<string, number[]> = { cow: [0.1, 0.34, 0.97, 1, 1], mixed: [0.08, 0.31, 0.93, 1, 1], buffalo: [0.06, 0.22, 0.88, 0.99, 1] }
;[0.03, 0.05, 0.1, 0.15, 0.2].forEach((level, i) => {
  for (const c of classes) {
    const rate = detection[c]![i]!
    const n = 360
    const half = Math.max(0.004, 1.96 * Math.sqrt((rate * (1 - rate)) / (n / 6)) * 0.9)
    m1Rows.push(`detection,water,${level},${c},${n},${Math.round(rate * n)},${rate},${Math.max(0, rate - half).toFixed(4)},${Math.min(1, rate + half).toFixed(4)}`)
  }
})
m1Rows.push('false_alarm,clean,0.0,all,21600,151,0.007,0.004,0.0105')

export const SAMPLE_M1 = m1Rows.join('\n')
export const SAMPLE_M4 = [
  'unit,metric,days_observed,sigma,threshold,overall_mean_bias,flagged,detection_date,onset_estimate_date,days_onset_to_detection,bias_estimate,ci_low,ci_high,prob_exceeds_threshold,method',
  'DCS-1108 / AMCU-32,fat,90,0.11,0.2,0.07,True,2026-11-30,2026-11-26,4,0.31,0.22,0.4,0.96,cusum',
  'DCS-1215 / AMCU-38,snf,90,0.16,0.3,-0.09,True,2026-12-05,2026-11-24,11,-0.37,-0.52,-0.21,0.83,cusum',
  'DCS-1041 / AMCU-17,fat,90,0.1,0.2,0.01,False,,,,,,,,cusum',
  'DCS-1103 / AMCU-26,snf,90,0.14,0.3,0.02,False,,,,,,,,cusum',
].join('\n')
export const SAMPLE_M2 = JSON.stringify({
  tolerance_days: 1, records_total: 41200, records_screened: 38950, flags_total: 212,
  recall_lab_tested_only: { value: 0.78, numerator: 39, denominator: 50, ci_low: 0.65, ci_high: 0.87 },
  precision_lab_tested_only: { value: 0.65, numerator: 39, denominator: 60, ci_low: 0.52, ci_high: 0.76 },
  specificity_lab_tested_only: { value: 0.9, numerator: 54, denominator: 60, ci_low: 0.8, ci_high: 0.95 },
})
export const SAMPLE_M7 = [
  'backend,ranking,n_alerts,base_rate,p_at_10,p_at_25,p_at_50,p_at_100,p_at_200,r_precision,avg_precision,p_at_25_seed_sd,p_at_100_seed_sd,escalation_rate',
  'engine-score,engine score,572,0.4668,1.0,1.0,1.0,1.0,0.915,0.7828,0.8939,0.0,0.095,',
  'rule,layer priority after safety policy,572,0.4668,1.0,1.0,1.0,1.0,0.86,0.7453,0.8444,0.0,0.09,0.0',
  'laya,layer priority (raw),572,0.4668,0.0,0.12,0.2,0.39,0.265,0.2547,0.3418,0.0,0.09,1.0',
  'laya,layer priority after safety policy,572,0.4668,1.0,1.0,1.0,1.0,0.86,0.7453,0.8444,0.0,0.09,1.0',
].join('\n')
