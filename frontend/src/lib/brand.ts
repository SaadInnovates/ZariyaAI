import { formatDate } from './format'

// Product identity in the interface (owner decision 2026-12-12): the user-facing frontend never names the AI
// models or providers that run behind Zariya. This is presentation only: the API still returns the real
// identifiers (they stay visible in Django Admin, behind the staff login), and no model, provider or call changes.

export const ASSISTANT_NAME = 'Zariya Assistant'
export const FORECAST_MODEL_NAME = 'Zariya forecast model'

/** Plain-language description of a forecast model family (never a product or vendor name). */
const FAMILY_LABEL: Record<string, string> = {
  foundation: 'Pretrained time-series model',
  ensemble: 'Pretrained model, fine-tuned on our prices',
  foundation_ft: 'Pretrained model, fine-tuned on our prices',
  xgboost: 'Gradient-boosted trees',
  lightgbm: 'Gradient-boosted trees',
  gbm: 'Gradient-boosted trees',
  baseline: 'Simple baseline',
  naive: 'Simple baseline',
  seasonal_naive: 'Seasonal baseline',
  statistical: 'Statistical model',
}

export function modelFamilyLabel(family: string | null | undefined): string {
  if (!family) return 'Forecasting model'
  return FAMILY_LABEL[family.toLowerCase()] ?? 'Forecasting model'
}

/** A model version such as "2026-12-04_be016995" is shown by its release date: "release of 4 Dec 2026". */
export function modelRelease(version: string | null | undefined): string {
  if (!version) return ''
  const date = /^\d{4}-\d{2}-\d{2}/.exec(version)?.[0]
  return date ? `release of ${formatDate(date)}` : `release ${version.slice(0, 12)}`
}

/** "Zariya forecast model, release of 4 Dec 2026" */
export function modelLabel(model: { version?: string | null } | null | undefined): string {
  const rel = modelRelease(model?.version)
  return rel ? `${FORECAST_MODEL_NAME}, ${rel}` : FORECAST_MODEL_NAME
}

// Identifiers that must not reach interface text, matched as whole tokens with any suffix
// ("gpt-oss-120b", "groq:openai/gpt-oss-120b", "chronos3_small", "xgb_from2008"). Only words that are not
// ordinary English, so normal sentences are never touched.
const LANGUAGE_MODEL = ['groq', 'openrouter', 'openai', 'anthropic', 'gpt', 'claude', 'gemini', 'gemma', 'llama', 'qwen', 'deepseek', 'mixtral', 'mistral']
const FORECAST_MODEL = ['chronos', 'timesfm', 'moirai', 'xgb', 'xgboost', 'lightgbm']
const ident = (words: string[]) => `(?:[a-z]+:)?(?:${words.join('|')})[\\w.\\-/:]*`
const VERSION = `(?:\\s+v?\\d{4}-\\d{2}-\\d{2}[\\w-]*)?`

const LM_RE = new RegExp(`\\b(?:(?:an?\\s+)?(?:AI\\s+)?model\\s+)?\\(?${ident(LANGUAGE_MODEL)}\\)?${VERSION}`, 'gi')
const FM_RE = new RegExp(`\\b(?:(?:the\\s+)?model\\s+)?${ident(FORECAST_MODEL)}${VERSION}`, 'gi')

const URDU = /[\u0600-\u06FF]/
// Urdu answers name the model as "ماڈل <id>" or "ماڈل: <id>"; the Urdu word goes too, or the result says "model" twice
const FM_UR_RE = new RegExp(`(?:ماڈل\\s*:?\\s*)?${FM_RE.source}`, 'gi')

/** Replaces model and provider identifiers in free text (server notes, error messages, answers) with product terms,
 *  in Urdu when the text is Urdu (an English phrase inside right-to-left Urdu breaks the line's reading order). */
export function scrubModelNames<T extends string | null | undefined>(text: T): T {
  if (!text) return text
  const ur = URDU.test(text)
  return (ur ? text.replace(FM_UR_RE, 'ذریعہ کا پیشگوئی ماڈل') : text.replace(FM_RE, 'the Zariya forecast model'))
    .replace(LM_RE, ur ? 'ذریعہ اسسٹنٹ' : 'the Zariya Assistant') as T
}
