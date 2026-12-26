import { BridgeMessage } from './messages';

class BridgeClient {
  private ws: WebSocket | null = null;
  private token: string;
  private onMessageCallback: ((msg: BridgeMessage) => void) | null = null;
  private reconnectAttempts = 0;
  private maxReconnectAttempts = 5;

  constructor(token: string) {
    this.token = token;
  }

  connect(): Promise<void> {
    return new Promise((resolve, reject) => {
      const wsUrl = "ws://127.0.0.1:8765";
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        this.reconnectAttempts = 0;
        this.ws?.send(JSON.stringify({ type: "hello", token: this.token }));
        resolve();
      };

      this.ws.onmessage = (event) => {
        try {
          const msg: BridgeMessage = JSON.parse(event.data);
          this.onMessageCallback?.(msg);
        } catch (e) {
          console.error('Failed to parse bridge message:', e);
        }
      };

      this.ws.onerror = (err) => {
        reject(err);
      };

      this.ws.onclose = () => {
        if (this.reconnectAttempts < this.maxReconnectAttempts) {
          this.reconnectAttempts++;
          setTimeout(() => this.connect(), 1000 * this.reconnectAttempts);
        }
      };
    });
  }

  send(message: BridgeMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    }
  }

  onMessage(callback: (msg: BridgeMessage) => void): void {
    this.onMessageCallback = callback;
  }

  disconnect(): void {
    this.ws?.close();
  }
}

export { BridgeClient };
