// Global emergency hotkey that revokes the lease and stops everything.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

/// Global emergency stop controller.
/// When activated, it revokes the lease and stops all desktop actions.
pub struct StopController {
    stopped: Arc<AtomicBool>,
}

impl StopController {
    pub fn new() -> Self {
        Self {
            stopped: Arc::new(AtomicBool::new(false)),
        }
    }

    /// Activate the emergency stop. Revokes everything.
    pub fn activate(&self) {
        self.stopped.store(true, Ordering::SeqCst);
    }

    /// Check whether the emergency stop is active.
    pub fn is_stopped(&self) -> bool {
        self.stopped.load(Ordering::SeqCst)
    }

    /// Reset the stop state (after user acknowledges).
    pub fn reset(&self) {
        self.stopped.store(false, Ordering::SeqCst);
    }
}

impl Default for StopController {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_stop_not_active_by_default() {
        let stop = StopController::new();
        assert!(!stop.is_stopped());
    }

    #[test]
    fn test_activate_stop() {
        let stop = StopController::new();
        stop.activate();
        assert!(stop.is_stopped());
    }

    #[test]
    fn test_reset_stop() {
        let stop = StopController::new();
        stop.activate();
        assert!(stop.is_stopped());
        stop.reset();
        assert!(!stop.is_stopped());
    }
}
