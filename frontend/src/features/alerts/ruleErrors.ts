import { ApiError } from "../../lib/api"

const RULE_ERRORS: Record<string, string> = {
  "alert_rule.name_required": "weatherAlerts.errors.nameRequired",
  "alert_rule.name_too_long": "weatherAlerts.errors.nameTooLong",
  "alert_rule.parameter_required": "weatherAlerts.errors.parameterRequired",
  "alert_rule.parameter_unknown": "weatherAlerts.errors.parameterInvalid",
  "alert_rule.parameter_invalid": "weatherAlerts.errors.parameterInvalid",
  "alert_rule.parameter_unavailable": "weatherAlerts.errors.parameterUnavailable",
  "alert_rule.condition_invalid": "weatherAlerts.errors.conditionInvalid",
  "alert_rule.threshold_required": "weatherAlerts.errors.thresholdRequired",
  "alert_rule.threshold_invalid": "weatherAlerts.errors.thresholdInvalid",
  "alert_rule.threshold_high_required": "weatherAlerts.errors.thresholdHighRequired",
  "alert_rule.threshold_order": "weatherAlerts.errors.thresholdRange",
  "alert_rule.threshold_range_invalid": "weatherAlerts.errors.thresholdRange",
  "alert_rule.lasting_h_invalid": "weatherAlerts.errors.lastingInvalid",
  "alert_rule.lasting_not_allowed": "weatherAlerts.errors.lastingNotAllowed",
  "alert_rule.horizon_not_allowed": "weatherAlerts.errors.horizonInvalid",
  "alert_rule.horizon_invalid": "weatherAlerts.errors.horizonInvalid",
  "alert_rule.blocks_required": "weatherAlerts.errors.blocksRequired",
  "alert_rule.block_not_in_farm": "weatherAlerts.errors.blockNotInFarm",
  "alert_rule.user_unknown": "weatherAlerts.errors.notifyRequired",
  "alert_rule.notify_required": "weatherAlerts.errors.notifyRequired",
  "alert_rule.channel_unavailable": "weatherAlerts.errors.channelUnavailable",
  "alert_rule.not_found": "weatherAlerts.errors.notFound",
  "conflict.version": "weatherAlerts.errors.conflict",
  "conflict.version_required": "weatherAlerts.errors.conflict",
}

export function ruleErrorKey(code: string): string {
  return RULE_ERRORS[code] ?? "weatherAlerts.errors.save"
}

export function ruleErrorState(error: unknown): {
  form: string | null
  fields: Record<string, string>
  conflict: boolean
} {
  if (!(error instanceof ApiError)) {
    return { form: "weatherAlerts.errors.save", fields: {}, conflict: false }
  }
  if (
    error.status === 409 ||
    error.status === 412 ||
    error.status === 428 ||
    error.code === "conflict.version" ||
    error.code === "conflict.version_required"
  ) {
    return { form: "weatherAlerts.errors.conflict", fields: {}, conflict: true }
  }
  const fields: Record<string, string> = {}
  for (const [field, code] of Object.entries(error.fields)) {
    const leaf = field.split(".").pop() ?? field
    fields[leaf] = ruleErrorKey(code)
  }
  if (Object.keys(fields).length > 0) {
    return { form: null, fields, conflict: false }
  }
  return { form: ruleErrorKey(error.code), fields: {}, conflict: false }
}
