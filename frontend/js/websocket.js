/**
 * WebSocket Client for Real-time Updates
 */

class WebSocketClient {
    constructor() {
        this.ws = null;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 10;
        this.reconnectDelay = 2000;
        this.handlers = {
            new_bond: [],
            high_volume: [],
            stats_update: [],
            connected: [],
            disconnected: []
        };
        this.pingInterval = null;
    }

    /**
     * Connect to WebSocket server
     */
    connect() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws`;

        try {
            this.ws = new WebSocket(wsUrl);

            this.ws.onopen = () => {
                console.log('[WS] Connected');
                this.reconnectAttempts = 0;
                this._emit('connected');
                this._startPing();
            };

            this.ws.onclose = () => {
                console.log('[WS] Disconnected');
                this._emit('disconnected');
                this._stopPing();
                this._reconnect();
            };

            this.ws.onerror = (error) => {
                console.error('[WS] Error:', error);
            };

            this.ws.onmessage = (event) => {
                this._handleMessage(event.data);
            };

        } catch (error) {
            console.error('[WS] Connection failed:', error);
            this._reconnect();
        }
    }

    /**
     * Handle incoming message
     */
    _handleMessage(data) {
        try {
            if (data === 'pong') return;

            const message = JSON.parse(data);
            const { type, data: payload } = message;

            if (this.handlers[type]) {
                this.handlers[type].forEach(handler => handler(payload));
            }
        } catch (error) {
            console.error('[WS] Failed to parse message:', error);
        }
    }

    /**
     * Register event handler
     */
    on(event, handler) {
        if (this.handlers[event]) {
            this.handlers[event].push(handler);
        }
        return () => this.off(event, handler);
    }

    /**
     * Remove event handler
     */
    off(event, handler) {
        if (this.handlers[event]) {
            this.handlers[event] = this.handlers[event].filter(h => h !== handler);
        }
    }

    /**
     * Emit event to handlers
     */
    _emit(event, data) {
        if (this.handlers[event]) {
            this.handlers[event].forEach(handler => handler(data));
        }
    }

    /**
     * Reconnect with exponential backoff
     */
    _reconnect() {
        if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('[WS] Max reconnect attempts reached');
            return;
        }

        this.reconnectAttempts++;
        const delay = this.reconnectDelay * Math.pow(1.5, this.reconnectAttempts - 1);

        console.log(`[WS] Reconnecting in ${delay}ms (attempt ${this.reconnectAttempts})`);

        setTimeout(() => {
            this.connect();
        }, delay);
    }

    /**
     * Start ping interval for keepalive
     */
    _startPing() {
        this.pingInterval = setInterval(() => {
            if (this.ws && this.ws.readyState === WebSocket.OPEN) {
                this.ws.send('ping');
            }
        }, 30000);
    }

    /**
     * Stop ping interval
     */
    _stopPing() {
        if (this.pingInterval) {
            clearInterval(this.pingInterval);
            this.pingInterval = null;
        }
    }

    /**
     * Close connection
     */
    disconnect() {
        this._stopPing();
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
    }
}

// Create and export singleton
window.wsClient = new WebSocketClient();
