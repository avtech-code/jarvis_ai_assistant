// Issue and expire desktop leases (task id plus expiry), one at a time.
// A WebSocket disconnect, the stop hotkey, or real user mouse/keyboard input revokes it.

use chrono::{Utc, Duration};
use std::sync::Mutex;

/// A desktop lease: only one task may use the mouse and keyboard at a time.
#[derive(Debug, Clone)]
pub struct Lease {
    pub task_id: String,
    pub expiry: chrono::DateTime<Utc>,
}

impl Lease {
    pub fn is_valid(&self) -> bool {
        Utc::now() < self.expiry
    }
}

/// Manages desktop leases. Only one lease may exist at a time.
pub struct LeaseManager {
    inner: Mutex<Option<Lease>>,
}

impl LeaseManager {
    pub fn new() -> Self {
        Self {
            inner: Mutex::new(None),
        }
    }

    /// Issue a lease for a task with the given TTL in seconds.
    /// Returns Err if a lease is already active.
    pub fn issue(&self, task_id: String, ttl_seconds: i64) -> Result<Lease, String> {
        let mut guard = self.inner.lock().unwrap();
        if guard.as_ref().map_or(false, |l| l.is_valid()) {
            return Err(format!(
                "lease already active for task {}",
                guard.as_ref().unwrap().task_id
            ));
        }
        let expiry = Utc::now() + Duration::seconds(ttl_seconds);
        let lease = Lease { task_id, expiry };
        *guard = Some(lease.clone());
        Ok(lease)
    }

    /// Check whether a given task id holds a valid lease.
    pub fn validate(&self, task_id: &str) -> bool {
        let guard = self.inner.lock().unwrap();
        match &*guard {
            Some(lease) if lease.task_id == task_id && lease.is_valid() => true,
            _ => false,
        }
    }

    /// Revoke the current lease, if any. Returns the revoked task id.
    pub fn revoke(&self) -> Option<String> {
        let mut guard = self.inner.lock().unwrap();
        let revoked = guard.take();
        revoked.map(|l| l.task_id)
    }

    /// Revoke the lease for a specific task id.
    pub fn revoke_for(&self, task_id: &str) -> bool {
        let mut guard = self.inner.lock().unwrap();
        match &*guard {
            Some(lease) if lease.task_id == task_id => {
                *guard = None;
                true
            }
            _ => false,
        }
    }

    /// Check if a lease is currently active.
    pub fn has_active_lease(&self) -> bool {
        let guard = self.inner.lock().unwrap();
        guard.as_ref().map_or(false, |l| l.is_valid())
    }

    /// Expire any lease whose TTL has passed.
    pub fn expire_stale(&self) {
        let mut guard = self.inner.lock().unwrap();
        if let Some(lease) = &*guard {
            if !lease.is_valid() {
                *guard = None;
            }
        }
    }
}

impl Default for LeaseManager {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_issue_and_validate_lease() {
        let manager = LeaseManager::new();
        let lease = manager.issue("task-1".to_string(), 60).unwrap();
        assert_eq!(lease.task_id, "task-1");
        assert!(lease.is_valid());
        assert!(manager.validate("task-1"));
    }

    #[test]
    fn test_only_one_lease_at_a_time() {
        let manager = LeaseManager::new();
        manager.issue("task-1".to_string(), 60).unwrap();
        let result = manager.issue("task-2".to_string(), 60);
        assert!(result.is_err());
        assert!(result.unwrap_err().contains("already active"));
    }

    #[test]
    fn test_lease_expiry() {
        let manager = LeaseManager::new();
        // Issue with 0-second TTL so it's immediately expired
        manager.issue("task-1".to_string(), 0).unwrap();
        // expire_stale should clear it
        manager.expire_stale();
        assert!(!manager.validate("task-1"));
        assert!(!manager.has_active_lease());
    }

    #[test]
    fn test_revoke_lease() {
        let manager = LeaseManager::new();
        manager.issue("task-1".to_string(), 60).unwrap();
        assert!(manager.has_active_lease());
        let revoked = manager.revoke();
        assert_eq!(revoked, Some("task-1".to_string()));
        assert!(!manager.has_active_lease());
    }

    #[test]
    fn test_revoke_for_specific_task() {
        let manager = LeaseManager::new();
        manager.issue("task-1".to_string(), 60).unwrap();
        assert!(manager.revoke_for("task-1"));
        assert!(!manager.has_active_lease());
        // Revoking again for same task returns false
        assert!(!manager.revoke_for("task-1"));
    }

    #[test]
    fn test_lease_rejected_without_valid_lease() {
        let manager = LeaseManager::new();
        assert!(!manager.validate("no-lease"));
        assert!(!manager.has_active_lease());
    }
}
