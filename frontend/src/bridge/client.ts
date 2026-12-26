import { BridgeMessage } from './messages';

const WS_URL = 'ws://127.0.0.1:8765';
const BAD_TOKEN = 4001;
const MAX_RECONNECTS = 5;

class BridgeClient {
  private ws: WebSocket | null = null;
  private token: string;
  private onMessageCallback: ((msg: BridgeMessage) => void) | null = null;
  private onStatusCallback: ((online: boolean) => void) | null = null;
  private attempts = 0;
  private closedByUser = false;
  private retryTimer: number | undefined;

  constructor(token: string) {
    this.token = token;
  }

  /** Resolves once the server has accepted the token, rejects otherwise. */
  connect(): Promise<void> {
    this.closedByUser = false;
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(WS_URL);
      this.ws = ws;
      let accepted = false;
      let timer: number | undefined;

      const accept = () => {
        if (accepted || ws.readyState !== WebSocket.OPEN) return;
        accepted = true;
        this.attempts = 0;
        window.clearTimeout(timer);
        this.onStatusCallback?.(true);
        resolve();
      };

      ws.onopen = () => {
        ws.send(JSON.stringify({ type: 'hello', token: this.token }));
        // A bad token is closed at once; surviving this long means accepted.
        timer = window.setTimeout(accept, 1000);
      };

      ws.onmessage = (event) => {
        accept();
        try {
          this.onMessageCallback?.(JSON.parse(event.data));
        } catch (e) {
          console.error('Failed to handle bridge message:', e);
        }
      };

      ws.onclose = (event) => {
        window.clearTimeout(timer);
        if (accepted) this.onStatusCallback?.(false);
        else reject(new Error(event.code === BAD_TOKEN ? 'bad token' : 'connection failed'));

        const retry = !this.closedByUser && event.code !== BAD_TOKEN && (accepted || this.attempts > 0);
        if (retry && this.attempts < MAX_RECONNECTS) {
          this.attempts++;
          this.retryTimer = window.setTimeout(() => this.connect().catch(() => {}), 1000 * this.attempts);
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

  onStatus(callback: (online: boolean) => void): void {
    this.onStatusCallback = callback;
  }

  disconnect(): void {
    this.closedByUser = true;
    window.clearTimeout(this.retryTimer);
    this.ws?.close();
  }
}

export { BridgeClient };
