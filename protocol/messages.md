# Bridge message formats

Every message exchanged between the brain and body over the localhost WebSocket.

## hello
Sent by the body on connect, carries the client secret token for authentication.
- `type`: "hello"
- `token`: string (secret token)

## ping / pong
Keep-alive heartbeat.
- `type`: "ping" — no other fields
- `type`: "pong" — no other fields

## action_request
Sent by the brain to request a desktop action.
- `type`: "action_request"
- `task_id`: string
- `action_type`: string (read, click, type, key, open_app, file_operations, send, delete, pay, submit, transfer, ...)
- `payload`: object (action-specific)

## action_result
Sent by the body in reply to an action_request.
- `type`: "action_result"
- `task_id`: string
- `status`: one of ok, denied, needs_approval, failed, stopped
- `reason`: string

## approval_needed
Sent by the body when user approval is required. The user's yes/no answer goes
straight to the body, never through the brain.
- `type`: "approval_needed"
- `task_id`: string
- `action`: string (description of the action needing approval)

## lease_granted
Sent by the body when a desktop lease is issued.
- `type`: "lease_granted"
- `task_id`: string
- `expiry`: string (ISO 8601 timestamp)

## lease_revoked
Sent by the body when a lease is revoked (disconnect, stop key, or user input).
- `type`: "lease_revoked"
- `task_id`: string
- `reason`: string

## stop
Emergency stop. Revokes the lease and stops everything.
- `type`: "stop"
- `reason`: string

## event
General asynchronous event from body to brain.
- `type`: "event"
- `kind`: string (e.g. "user_input", "lease_expired", "stop_pressed", "audio_started", "audio_stopped")
- `data`: object

## audio_chunk
Sent by the body to stream captured microphone audio to the brain.
- `type`: "audio_chunk"
- `task_id`: string (optional, links to a task if the audio triggers one)
- `sample_rate`: integer (e.g. 16000)
- `channels`: integer (e.g. 1)
- `format`: string (e.g. "s16le")
- `data`: string (base64-encoded PCM audio bytes)
- `is_speech`: boolean (true if VAD detected speech in this chunk)

## audio_playback
Sent by the brain to ask the body to play TTS audio.
- `type`: "audio_playback"
- `task_id`: string (optional)
- `sample_rate`: integer
- `channels`: integer
- `format`: string
- `data`: string (base64-encoded PCM audio bytes)

## audio_playback_done
Sent by the body when playback of an audio_playback chunk finishes.
- `type`: "audio_playback_done"
- `task_id`: string

## barge_in
Sent by the body when the user starts speaking while Jarvis is playing audio.
- `type`: "barge_in"
- `task_id`: string (optional)
- `reason`: string (e.g. "user_speech_detected")
