// Append every action and decision to an audit log. Redact secrets.

use std::fs::{OpenOptions, File};
use std::io::Write;
use std::path::Path;
use std::sync::Mutex;
use chrono::Utc;

// Patterns for secrets that should never appear in the audit log.
const SECRET_PATTERNS: &[&str] = &[
    "sk-",
    "AKIA",
    "password",
    "passwd",
    "api_key",
    "apikey",
    "secret",
];

/// Redact secrets from a string before logging.
pub fn redact(text: &str) -> String {
    let mut result = text.to_string();
    for pattern in SECRET_PATTERNS {
        // Simple substring redaction: replace the pattern occurrence with [REDACTED]
        // A more robust version would use regex word-boundary matching.
        if result.to_lowercase().contains(&pattern.to_lowercase()) {
            result = "[REDACTED]".to_string();
            break;
        }
    }
    result
}

/// The audit logger. Writes timestamped entries to a log file.
pub struct AuditLogger {
    inner: Mutex<Option<File>>,
}

impl AuditLogger {
    /// Create a new audit logger that appends to `log_path`.
    pub fn new(log_path: &Path) -> std::io::Result<Self> {
        if let Some(dir) = log_path.parent() {
            std::fs::create_dir_all(dir)?;
        }
        let file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(log_path)?;
        Ok(Self {
            inner: Mutex::new(Some(file)),
        })
    }

    /// Log an entry with the given action and details.
    pub fn log(&self, action: &str, details: &str) {
        let timestamp = Utc::now().to_rfc3339();
        let entry = format!("{} | {} | {}\n", timestamp, redact(action), redact(details));
        if let Ok(mut guard) = self.inner.lock() {
            if let Some(ref mut file) = *guard {
                let _ = file.write_all(entry.as_bytes());
                let _ = file.flush();
            }
        }
    }

    /// Log an action result (status + reason).
    pub fn log_action_result(&self, task_id: &str, status: &str, reason: &str) {
        self.log(
            &format!("action_result task_id={} status={}", task_id, status),
            reason,
        );
    }
}

impl Default for AuditLogger {
    fn default() -> Self {
        Self::new(Path::new("data/audit.log")).expect("failed to create audit logger")
    }
}