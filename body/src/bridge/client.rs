// WebSocket client that connects with a secret token and reconnects with backoff.
// Maintains a single authenticated connection for both reading and sending.
// `send` reuses the existing connection instead of opening a new one.

use crate::bridge::messages::{BridgeMessage, Hello};
use tokio_tungstenite::{connect_async, tungstenite::protocol::Message};
use url::Url;
use std::time::Duration;
use std::sync::Arc;
use tokio::sync::{mpsc, Mutex};
use futures_util::stream::StreamExt;
use futures_util::sink::SinkExt;

/// Configuration for the bridge client.
#[derive(Clone)]
pub struct ClientConfig {
    pub host: String,
    pub port: u16,
    pub token: String,
    pub initial_backoff_ms: u64,
    pub max_backoff_ms: u64,
}

impl Default for ClientConfig {
    fn default() -> Self {
        Self {
            host: "127.0.0.1".to_string(),
            port: 8765,
            token: String::new(),
            initial_backoff_ms: 500,
            max_backoff_ms: 30_000,
        }
    }
}

/// A sender handle that can be cloned and used to send messages
/// over the existing WebSocket connection. Reuses the same connection
/// instead of opening a new one for each message.
#[derive(Clone)]
pub struct BridgeSender {
    inner: Arc<Mutex<Option<mpsc::UnboundedSender<BridgeMessage>>>>,
}

impl BridgeSender {
    /// Send a message over the existing WebSocket connection.
    /// Returns an error if no connection is currently established.
    pub async fn send(&self, msg: BridgeMessage) -> Result<(), Box<dyn std::error::Error + Send + Sync>> {
        let guard = self.inner.lock().await;
        if let Some(tx) = guard.as_ref() {
            tx.send(msg)?;
        } else {
            return Err("no active WebSocket connection".into());
        }
        Ok(())
    }
}

/// The bridge client. Connects to the brain WebSocket server with a secret token
/// and reconnects with exponential backoff on disconnect.
pub struct BridgeClient {
    config: ClientConfig,
    ws_url: Url,
}

impl BridgeClient {
    pub fn new(config: ClientConfig) -> Self {
        let ws_url = Url::parse(&format!("ws://{}:{}", config.host, config.port))
            .expect("invalid WebSocket URL");
        Self { config, ws_url }
    }

    /// Connect and authenticate, running the connection loop internally
    /// with reconnect backoff. `on_message` is called for each received message.
    /// `on_sender` is called with a `BridgeSender` that can be used to send
    /// messages over the existing connection (reused across reconnections).
    pub async fn run<F, G>(&self, mut on_message: F, mut on_sender: G)
    where
        F: FnMut(BridgeMessage) + Send + 'static,
        G: FnMut(BridgeSender) + Send + 'static,
    {
        let inner: Arc<Mutex<Option<mpsc::UnboundedSender<BridgeMessage>>>> =
            Arc::new(Mutex::new(None));
        let sender = BridgeSender { inner: inner.clone() };

        // Give the sender to the caller immediately
        on_sender(sender.clone());

        let config = self.config.clone();
        let ws_url = self.ws_url.clone();

        let mut backoff = config.initial_backoff_ms;

        loop {
            let (tx, mut rx) = mpsc::unbounded_channel::<BridgeMessage>();

            // Update the sender's channel so it can send on this connection
            {
                let mut guard = inner.lock().await;
                *guard = Some(tx);
            }

            match self.connect_once(&mut rx, &mut on_message).await {
                Ok(()) => backoff = config.initial_backoff_ms,
                Err(e) => eprintln!("bridge client error: {}", e),
            }

            // Clear the channel on disconnect
            {
                let mut guard = inner.lock().await;
                *guard = None;
            }

            tokio::time::sleep(Duration::from_millis(backoff)).await;
            backoff = (backoff * 2).min(config.max_backoff_ms);
        }
    }

    /// Single connection attempt: open WS, send hello, then run two tasks:
    /// one reading from WebSocket (calling on_message), one reading from the
    /// channel (sending to WebSocket).
    async fn connect_once<F>(
        &self,
        rx: &mut mpsc::UnboundedReceiver<BridgeMessage>,
        on_message: &mut F,
    ) -> Result<(), Box<dyn std::error::Error + Send + Sync>>
    where
        F: FnMut(BridgeMessage),
    {
        let (ws_stream, _) = connect_async(self.ws_url.clone()).await?;
        let (mut write, mut read) = ws_stream.split();

        // Send hello with token
        let hello = Hello {
            token: self.config.token.clone(),
        };
        let hello_json = serde_json::to_string(&BridgeMessage::Hello(hello))?;
        write
            .send(Message::Text(hello_json.into()))
            .await?;

        // Run read and write tasks concurrently
        let read_fut = async {
            while let Some(msg) = read.next().await {
                match msg? {
                    Message::Text(text) => {
                        match serde_json::from_str::<BridgeMessage>(&text) {
                            Ok(parsed) => on_message(parsed),
                            Err(e) => eprintln!("failed to parse bridge message: {}", e),
                        }
                    }
                    Message::Close(_) => break,
                    _ => {}
                }
            }
            Ok::<(), Box<dyn std::error::Error + Send + Sync>>(())
        };

        let write_fut = async {
            while let Some(msg) = rx.recv().await {
                let json = serde_json::to_string(&msg)?;
                write.send(Message::Text(json.into())).await?;
            }
            Ok::<(), Box<dyn std::error::Error + Send + Sync>>(())
        };

        // Run both until one completes (disconnect)
        tokio::select! {
            res = read_fut => res?,
            res = write_fut => res?,
        }

        Ok(())
    }
}

impl Default for BridgeClient {
    fn default() -> Self {
        Self::new(ClientConfig::default())
    }
}
