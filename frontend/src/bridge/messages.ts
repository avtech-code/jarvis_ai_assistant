export type ActionStatus = 'ok' | 'denied' | 'needs_approval' | 'failed' | 'stopped';

export interface BridgeMessage {
  type: string;
  [key: string]: any;
}

export interface Hello extends BridgeMessage {
  type: 'hello';
  token: string;
}

export interface Ping extends BridgeMessage {
  type: 'ping';
}

export interface Pong extends BridgeMessage {
  type: 'pong';
}

export interface ActionRequest extends BridgeMessage {
  type: 'action_request';
  task_id: string;
  action_type: string;
  payload: Record<string, any>;
}

export interface ActionResult extends BridgeMessage {
  type: 'action_result';
  task_id: string;
  status: ActionStatus;
  reason: string;
}

export interface ApprovalNeeded extends BridgeMessage {
  type: 'approval_needed';
  task_id: string;
  action: string;
}

export interface LeaseRequest extends BridgeMessage {
  type: 'lease_request';
  task_id: string;
}

export interface LeaseGranted extends BridgeMessage {
  type: 'lease_granted';
  task_id: string;
  expiry: string;
}

export interface LeaseRevoked extends BridgeMessage {
  type: 'lease_revoked';
  task_id: string;
  reason: string;
}

export interface Stop extends BridgeMessage {
  type: 'stop';
  reason: string;
}

export interface Event extends BridgeMessage {
  type: 'event';
  kind: string;
  data: Record<string, any>;
}

export interface AudioChunk extends BridgeMessage {
  type: 'audio_chunk';
  task_id?: string;
  sample_rate: number;
  channels: number;
  format: string;
  data: string;
  is_speech: boolean;
  level: number;
}


export interface AudioPlayback extends BridgeMessage {
  type: 'audio_playback';
  task_id?: string;
  sample_rate: number;
  channels: number;
  format: string;
  data: string;
}

export interface AudioPlaybackDone extends BridgeMessage {
  type: 'audio_playback_done';
  task_id?: string;
}

export interface BargeIn extends BridgeMessage {
  type: 'barge_in';
  task_id?: string;
  reason: string;
}
