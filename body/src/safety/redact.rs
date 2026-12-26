// Remove secrets from logs and events.

use std::collections::HashSet;

// Patterns that indicate a secret should be redacted.
const SECRET_SUBSTRINGS: &[&str] = &[
    "sk-",        // API keys
    "AKIA",       // AWS access keys
    "password",
    "passwd",
    "api_key",
    "apikey",
    "secret",
    "token",
    "authorization",
];

/// Redact secrets from a string, replacing the entire string with [REDACTED]
/// if any secret pattern is found.
pub fn redact(text: &str) -> String {
    let lower = text.to_lowercase();
    for pattern in SECRET_SUBSTRINGS {
        if lower.contains(&pattern.to_lowercase()) {
            return "[REDACTED]".to_string();
        }
    }
    text.to_string()
}

/// Redact all fields in a set of key-value pairs.
pub fn redact_map(pairs: &[(&str, &str)]) -> Vec<(String, String)> {
    pairs
        .iter()
        .map(|(k, v)| (redact(k), redact(v)))
        .collect()
}

/// A set of known secret keys that should always be redacted.
pub struct SecretKeys {
    keys: HashSet<String>,
}

impl SecretKeys {
    pub fn new() -> Self {
        Self {
            keys: SECRET_SUBSTRINGS.iter().map(|s| s.to_string()).collect(),
        }
    }

    pub fn contains(&self, key: &str) -> bool {
        self.keys.iter().any(|k| key.to_lowercase().contains(k))
    }
}

impl Default for SecretKeys {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_redact_api_key() {
        let result = redact("sk-1234567890abcdef");
        assert_eq!(result, "[REDACTED]");
    }

    #[test]
    fn test_redact_password() {
        let result = redact("password=hunter2");
        assert_eq!(result, "[REDACTED]");
    }

    #[test]
    fn test_redact_aws_key() {
        let result = redact("AKIAIOSFODNN7EXAMPLE");
        assert_eq!(result, "[REDACTED]");
    }

    #[test]
    fn test_redact_normal_text_unchanged() {
        let result = redact("hello world");
        assert_eq!(result, "hello world");
    }

    #[test]
    fn test_redact_map() {
        let pairs = [("action", "click"), ("api_key", "sk-abc123")];
        let redacted = redact_map(&pairs);
        assert_eq!(redacted[0].0, "action");
        assert_eq!(redacted[0].1, "click");
        assert_eq!(redacted[1].0, "[REDACTED]");
        assert_eq!(redacted[1].1, "[REDACTED]");
    }
}
