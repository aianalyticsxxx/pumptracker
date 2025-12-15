/**
 * Browser Notifications Manager
 */

class NotificationManager {
    constructor() {
        this.enabled = false;
        this.permission = Notification.permission;
        this.soundEnabled = true;
        this.audioContext = null;
    }

    /**
     * Request notification permission
     */
    async requestPermission() {
        if (!('Notification' in window)) {
            console.warn('Browser does not support notifications');
            return false;
        }

        if (this.permission === 'granted') {
            this.enabled = true;
            return true;
        }

        if (this.permission === 'denied') {
            return false;
        }

        const result = await Notification.requestPermission();
        this.permission = result;
        this.enabled = result === 'granted';
        return this.enabled;
    }

    /**
     * Toggle notifications on/off
     */
    async toggle() {
        if (!this.enabled) {
            const granted = await this.requestPermission();
            return granted;
        } else {
            this.enabled = false;
            return false;
        }
    }

    /**
     * Show a notification
     */
    show(title, options = {}) {
        if (!this.enabled) return;

        const notification = new Notification(title, {
            icon: '/favicon.ico',
            badge: '/favicon.ico',
            vibrate: [200, 100, 200],
            requireInteraction: false,
            silent: this.soundEnabled ? false : true,
            ...options
        });

        // Play custom sound
        if (this.soundEnabled) {
            this.playSound();
        }

        // Auto close after 5 seconds
        setTimeout(() => notification.close(), 5000);

        // Handle click
        notification.onclick = () => {
            window.focus();
            notification.close();
            if (options.onClick) options.onClick();
        };

        return notification;
    }

    /**
     * Show new bond notification
     */
    showNewBond(token) {
        return this.show('New Token Bonded!', {
            body: `${token.name} (${token.symbol}) has graduated to Raydium`,
            tag: `bond-${token.mint_address}`,
            onClick: () => {
                // Could open modal or navigate
                window.dispatchEvent(new CustomEvent('token-click', { detail: token }));
            }
        });
    }

    /**
     * Show high volume notification
     */
    showHighVolume(token) {
        return this.show('High Volume Alert', {
            body: `${token.name} (${token.symbol}) has above average volume`,
            tag: `volume-${token.mint_address}`,
            onClick: () => {
                window.dispatchEvent(new CustomEvent('token-click', { detail: token }));
            }
        });
    }

    /**
     * Play notification sound
     */
    playSound() {
        try {
            // Create audio context if needed
            if (!this.audioContext) {
                this.audioContext = new (window.AudioContext || window.webkitAudioContext)();
            }

            // Create a simple beep sound
            const oscillator = this.audioContext.createOscillator();
            const gainNode = this.audioContext.createGain();

            oscillator.connect(gainNode);
            gainNode.connect(this.audioContext.destination);

            // Two-tone notification sound
            oscillator.frequency.setValueAtTime(880, this.audioContext.currentTime);
            oscillator.frequency.setValueAtTime(1100, this.audioContext.currentTime + 0.1);

            gainNode.gain.setValueAtTime(0.3, this.audioContext.currentTime);
            gainNode.gain.exponentialRampToValueAtTime(0.01, this.audioContext.currentTime + 0.3);

            oscillator.start(this.audioContext.currentTime);
            oscillator.stop(this.audioContext.currentTime + 0.3);
        } catch (error) {
            console.warn('Failed to play sound:', error);
        }
    }
}

// Create and export singleton
window.notifications = new NotificationManager();
