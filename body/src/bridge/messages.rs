// Serde message types mirroring the Python Pydantic bridge messages.
// Fields must match brain/jarvis/bridge/messages.py exactly.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(tag = "type", rename_all = "snake_case")]
pub enum BridgeMessage {
    Hello(Hello),
    Ping(Ping),
    Pong(Pong),
    ActionRequest(ActionRequest),
    ActionResult(ActionResult),
    ApprovalNeeded(ApprovalNeeded),
    LeaseRequest(LeaseRequest),
    LeaseGranted(LeaseGranted),
    LeaseRevoked(LeaseRevoked),
    Stop(Stop),
    Event(Event),
    AudioChunk(AudioChunk),
    AudioPlayback(AudioPlayback),
    AudioPlaybackDone(AudioPlaybackDone),
    BargeIn(BargeIn),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Hello {
    pub token: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Ping;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Pong;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActionRequest {
    pub task_id: String,
    pub action_type: String,
    #[serde(default)]
    pub payload: serde_json::Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ActionResult {
    pub task_id: String,
    pub status: ActionStatus,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub enum ActionStatus {
    #[serde(rename = "lease_granted")]
    LeaseGranted,
    #[serde(rename = "ok")]
    Ok,
    #[serde(rename = "denied")]
    Denied,
    #[serde(rename = "needs_approval")]
    NeedsApproval,
    #[serde(rename = "failed")]
    Failed,
    #[serde(rename = "stopped")]
    Stopped,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ApprovalNeeded {
    pub task_id: String,
    pub action: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeaseRequest {
    pub task_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeaseGranted {
    pub task_id: String,
    pub expiry: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LeaseRevoked {
    pub task_id: String,
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Stop {
    pub reason: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Event {
    pub kind: String,
    #[serde(default)]
    pub data: serde_json::Value,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioChunk {
    #[serde(default)]
    pub task_id: Option<String>,
    #[serde(default = "default_sample_rate")]
    pub sample_rate: i32,
    #[serde(default = "default_channels")]
    pub channels: i32,
    #[serde(default = "default_format")]
    pub format: String,
    pub data: String, // base64-encoded PCM audio bytes
    #[serde(default)]
    pub is_speech: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioPlayback {
    #[serde(default)]
    pub task_id: Option<String>,
    #[serde(default = "default_sample_rate_tts")]
    pub sample_rate: i32,
    #[serde(default = "default_channels")]
    pub channels: i32,
    #[serde(default = "default_format")]
    pub format: String,
    pub data: String, // base64-encoded PCM audio bytes
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AudioPlaybackDone {
    #[serde(default)]
    pub task_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BargeIn {
    #[serde(default)]
    pub task_id: Option<String>,
    #[serde(default = "default_barge_in_reason")]
    pub reason: String,
}

fn default_sample_rate() -> i32 {
    16000
}

fn default_sample_rate_tts() -> i32 {
    22050
}

fn default_channels() -> i32 {
    1
}

fn default_format() -> String {
    "s16le".to_string()
}

fn default_barge_in_reason() -> String {
    "user_speech_detected".to_string()
}

impl BridgeMessage {
    /// Serialize to JSON string.
    pub fn to_json(&self) -> Result<String, serde_json::Error> {
        serde_json::to_string(self)
    }

    /// Parse a JSON string into a BridgeMessage.
    pub fn from_json(s: &str) -> Result<BridgeMessage, serde_json::Error> {
        serde_json::from_str(s)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_hello_roundtrip() {
        let msg = BridgeMessage::Hello(Hello {
            token: "secret123".to_string(),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        assert!(matches!(parsed, BridgeMessage::Hello(h) if h.token == "secret123"));
    }

    #[test]
    fn test_ping_roundtrip() {
        let msg = BridgeMessage::Ping(Ping);
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        assert!(matches!(parsed, BridgeMessage::Ping(_)));
    }

    #[test]
    fn test_pong_roundtrip() {
        let msg = BridgeMessage::Pong(Pong);
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        assert!(matches!(parsed, BridgeMessage::Pong(_)));
    }

    #[test]
    fn test_action_request_roundtrip() {
        let msg = BridgeMessage::ActionRequest(ActionRequest {
            task_id: "t1".to_string(),
            action_type: "click".to_string(),
            payload: serde_json::json!({"x": 100, "y": 200}),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::ActionRequest(req) => {
                assert_eq!(req.task_id, "t1");
                assert_eq!(req.action_type, "click");
            }
            _ => panic!("expected ActionRequest"),
        }
    }

    #[test]
    fn test_action_result_all_statuses() {
        for status in &[
            ActionStatus::Ok,
            ActionStatus::Denied,
            ActionStatus::NeedsApproval,
            ActionStatus::Failed,
            ActionStatus::Stopped,
        ] {
            let msg = BridgeMessage::ActionResult(ActionResult {
                task_id: "t1".to_string(),
                status: status.clone(),
                reason: "done".to_string(),
            });
            let json = msg.to_json().unwrap();
            let parsed = BridgeMessage::from_json(&json).unwrap();
            assert!(matches!(parsed, BridgeMessage::ActionResult(r) if r.status == *status));
        }
    }

    #[test]
    fn test_approval_needed_roundtrip() {
        let msg = BridgeMessage::ApprovalNeeded(ApprovalNeeded {
            task_id: "t1".to_string(),
            action: "click button".to_string(),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::ApprovalNeeded(a) => assert_eq!(a.action, "click button"),
            _ => panic!("expected ApprovalNeeded"),
        }
    }

    #[test]
    fn test_lease_granted_roundtrip() {
        let msg = BridgeMessage::LeaseGranted(LeaseGranted {
            task_id: "t1".to_string(),
            expiry: "2026-12-25T12:00:00Z".to_string(),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::LeaseGranted(l) => assert_eq!(l.expiry, "2026-12-25T12:00:00Z"),
            _ => panic!("expected LeaseGranted"),
        }
    }

    #[test]
    fn test_lease_revoked_roundtrip() {
        let msg = BridgeMessage::LeaseRevoked(LeaseRevoked {
            task_id: "t1".to_string(),
            reason: "disconnect".to_string(),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::LeaseRevoked(l) => assert_eq!(l.reason, "disconnect"),
            _ => panic!("expected LeaseRevoked"),
        }
    }

    #[test]
    fn test_stop_roundtrip() {
        let msg = BridgeMessage::Stop(Stop {
            reason: "emergency".to_string(),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::Stop(s) => assert_eq!(s.reason, "emergency"),
            _ => panic!("expected Stop"),
        }
    }

    #[test]
    fn test_event_roundtrip() {
        let msg = BridgeMessage::Event(Event {
            kind: "user_input".to_string(),
            data: serde_json::json!({"key": "x"}),
        });
        let json = msg.to_json().unwrap();
        let parsed = BridgeMessage::from_json(&json).unwrap();
        match parsed {
            BridgeMessage::Event(e) => assert_eq!(e.kind, "user_input"),
            _ => panic!("expected Event"),
        }
    }

    #[test]
    fn test_action_status_serialization() {
        assert_eq!(serde_json::to_string(&ActionStatus::Ok).unwrap(), "\"ok\"");
        assert_eq!(
            serde_json::to_string(&ActionStatus::Denied).unwrap(),
            "\"denied\""
        );
        assert_eq!(
            serde_json::to_string(&ActionStatus::NeedsApproval).unwrap(),
            "\"needs_approval\""
        );
        assert_eq!(
            serde_json::to_string(&ActionStatus::Failed).unwrap(),
            "\"failed\""
        );
        assert_eq!(
            serde_json::to_string(&ActionStatus::Stopped).unwrap(),
            "\"stopped\""
        );
    }
}