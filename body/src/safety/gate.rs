// Load body/permissions.toml and return ok, needs_approval, or denied per action, with a reason.

use serde::Deserialize;
use std::collections::HashMap;
use std::path::Path;

/// The decision returned by the gate for every desktop action.
#[derive(Debug, Clone, PartialEq, Copy)]
pub enum GateDecision {
    /// The action is allowed to proceed.
    Ok,
    /// The action requires user approval before proceeding.
    NeedsApproval,
    /// The action is denied and must not be retried in another form.
    Denied,
    /// The action failed (e.g., unsupported action type).
    Failed,
    /// The action was stopped (emergency stop).
    Stopped,
}

/// The parsed permission policy from body/permissions.toml.
#[derive(Debug, Deserialize)]
struct PermissionsFile {
    actions: HashMap<String, ActionRule>,
}

#[derive(Debug, Deserialize)]
struct ActionRule {
    default: String,
}

/// The safety gate: the final decision-maker for all desktop actions.
pub struct Gate {
    rules: HashMap<String, GateDecision>,
}

impl Gate {
    /// Load the policy from a TOML file.
    pub fn load(path: &Path) -> Result<Self, Box<dyn std::error::Error + Send + Sync>> {
        let content = std::fs::read_to_string(path)?;
        let parsed: PermissionsFile = toml::from_str(&content)?;

        let mut rules = HashMap::new();
        for (action, rule) in parsed.actions {
            let decision = match rule.default.as_str() {
                "safe" => GateDecision::Ok,
                "ask" => GateDecision::NeedsApproval,
                "blocked" => GateDecision::Denied,
                "needs_approval" => GateDecision::NeedsApproval,
                _ => GateDecision::NeedsApproval, // unknown -> ask
            };
            rules.insert(action, decision);
        }

        Ok(Self { rules })
    }

    /// Evaluate an action against the policy. Returns the decision and a reason.
    /// Unknown actions default to ask.
    pub fn evaluate(&self, action_type: &str) -> (GateDecision, String) {
        let decision = self
            .rules
            .get(action_type)
            .copied()
            .unwrap_or(GateDecision::NeedsApproval);

        let reason = match decision {
            GateDecision::Ok => format!("action '{}' is safe", action_type),
            GateDecision::NeedsApproval => {
                format!("action '{}' requires user approval", action_type)
            }
            GateDecision::Denied => format!("action '{}' is blocked by policy", action_type),
            GateDecision::Failed => format!("action '{}' failed", action_type),
            GateDecision::Stopped => format!("action '{}' was stopped", action_type),
        };

        (decision, reason)
    }
}

impl Default for Gate {
    fn default() -> Self {
        Self {
            rules: HashMap::new(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn make_gate() -> Gate {
        let mut rules = HashMap::new();
        rules.insert("read".to_string(), GateDecision::Ok);
        rules.insert("click".to_string(), GateDecision::NeedsApproval);
        rules.insert("send".to_string(), GateDecision::NeedsApproval);
        rules.insert("delete".to_string(), GateDecision::NeedsApproval);
        rules.insert("pay".to_string(), GateDecision::Denied);
        rules.insert("submit".to_string(), GateDecision::NeedsApproval);
        rules.insert("transfer".to_string(), GateDecision::Denied);
        Gate { rules }
    }

    #[test]
    fn test_allow_safe_action() {
        let gate = make_gate();
        let (decision, reason) = gate.evaluate("read");
        assert_eq!(decision, GateDecision::Ok);
        assert!(reason.contains("safe"));
    }

    #[test]
    fn test_deny_blocked_action() {
        let gate = make_gate();
        let (decision, reason) = gate.evaluate("pay");
        assert_eq!(decision, GateDecision::Denied);
        assert!(reason.contains("blocked"));
    }

    #[test]
    fn test_approval_for_sensitive_action() {
        let gate = make_gate();
        let (decision, reason) = gate.evaluate("click");
        assert_eq!(decision, GateDecision::NeedsApproval);
        assert!(reason.contains("approval"));
    }

    #[test]
    fn test_unknown_action_defaults_to_ask() {
        let gate = make_gate();
        let (decision, _reason) = gate.evaluate("completely_unknown_action");
        assert_eq!(decision, GateDecision::NeedsApproval);
    }

    #[test]
    fn test_denied_is_not_retried() {
        // The body never retries a denied action in another form.
        // This is enforced by the caller (desktop agent), verified here by
        // confirming that Denied is a distinct terminal decision.
        let gate = make_gate();
        let (decision, _) = gate.evaluate("pay");
        assert_eq!(decision, GateDecision::Denied);
        let (decision2, _) = gate.evaluate("transfer");
        assert_eq!(decision2, GateDecision::Denied);
    }
}
