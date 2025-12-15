/**
 * Pump Tracker - Main Application
 */

class PumpTracker {
    constructor() {
        this.currentTab = 'bonded';
        this.bondedTokens = [];
        this.volumeTokens = [];
        this.highMcapTokens = [];
        this.isLoading = true;
        this.filter7d = false;

        // DOM elements
        this.grid = document.getElementById('token-grid');
        this.modal = document.getElementById('token-modal');
        this.modalBody = document.getElementById('modal-body');
        this.toastContainer = document.getElementById('toast-container');
        this.filter7dToggle = document.getElementById('filter-7d');

        this.init();
    }

    async init() {
        // Set up event listeners
        this.setupTabs();
        this.setupModal();
        this.setupNotifications();
        this.setup7dFilter();

        // Connect WebSocket
        this.setupWebSocket();

        // Load initial data
        await this.loadData();

        // Update stats periodically
        setInterval(() => this.updateStats(), 30000);
    }

    /**
     * Set up 7D high market cap filter toggle
     */
    setup7dFilter() {
        if (!this.filter7dToggle) return;

        this.filter7dToggle.addEventListener('click', async () => {
            this.filter7d = !this.filter7d;
            this.filter7dToggle.classList.toggle('active', this.filter7d);
            this.filter7dToggle.querySelector('.filter-status').textContent = this.filter7d ? 'ON' : 'OFF';

            if (this.filter7d) {
                // Load and show high mcap tokens from last 7 days
                await this.loadHighMcapTokens();
                this.renderHighMcapTokens();
            } else {
                // Go back to normal view
                this.renderTokens();
            }
        });
    }

    /**
     * Load high market cap tokens from last 7 days
     */
    async loadHighMcapTokens() {
        try {
            this.highMcapTokens = await window.api.getHighMcapTokens7d(50);
        } catch (error) {
            console.error('Failed to load high mcap tokens:', error);
            this.highMcapTokens = [];
        }
    }

    /**
     * Load bonded tokens
     */
    async loadBondedTokens() {
        try {
            this.bondedTokens = await window.api.getBondedTokens(50);
            this.updateTabCounts();
            if (this.currentTab === 'bonded' && !this.filter7d) {
                this.renderTokens();
            }
        } catch (error) {
            console.error('Failed to load bonded tokens:', error);
        }
    }

    /**
     * Set up tab navigation
     */
    setupTabs() {
        const tabs = document.querySelectorAll('.tab');
        tabs.forEach(tab => {
            tab.addEventListener('click', () => {
                const tabName = tab.dataset.tab;
                this.switchTab(tabName);
            });
        });
    }

    /**
     * Switch between tabs
     */
    switchTab(tabName) {
        this.currentTab = tabName;

        // Update tab UI
        document.querySelectorAll('.tab').forEach(tab => {
            tab.classList.toggle('active', tab.dataset.tab === tabName);
        });

        // Render tokens
        this.renderTokens();
    }

    /**
     * Set up modal functionality
     */
    setupModal() {
        // Close on backdrop click
        this.modal.querySelector('.modal-backdrop').addEventListener('click', () => {
            this.closeModal();
        });

        // Close on button click
        this.modal.querySelector('.modal-close').addEventListener('click', () => {
            this.closeModal();
        });

        // Close on escape key
        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') this.closeModal();
        });

        // Listen for token click events
        window.addEventListener('token-click', (e) => {
            this.openModal(e.detail);
        });
    }

    /**
     * Set up notification toggle
     */
    setupNotifications() {
        const toggle = document.getElementById('notif-toggle');
        const status = toggle.querySelector('.notif-status');

        toggle.addEventListener('click', async () => {
            const enabled = await window.notifications.toggle();
            toggle.classList.toggle('active', enabled);
            status.textContent = enabled ? 'ON' : 'OFF';
        });
    }

    /**
     * Set up WebSocket handlers
     */
    setupWebSocket() {
        window.wsClient.on('connected', () => {
            console.log('WebSocket connected');
        });

        window.wsClient.on('new_bond', (data) => {
            this.handleNewBond(data);
        });

        window.wsClient.on('high_volume', (data) => {
            this.handleHighVolume(data);
        });

        window.wsClient.on('stats_update', (data) => {
            this.updateStatsUI(data);
        });

        window.wsClient.connect();
    }

    /**
     * Load initial data
     */
    async loadData() {
        this.isLoading = true;
        this.renderLoading();

        try {
            // Load all data in parallel
            const [bonded, volume, stats] = await Promise.all([
                window.api.getBondedTokens(50),
                window.api.getHighVolumeTokens(),
                window.api.getStats()
            ]);

            this.bondedTokens = bonded;
            this.volumeTokens = volume;

            this.updateStatsUI(stats);
            this.updateTabCounts();
            this.renderTokens();

        } catch (error) {
            console.error('Failed to load data:', error);
            this.renderError();
        } finally {
            this.isLoading = false;
        }
    }

    /**
     * Update stats periodically
     */
    async updateStats() {
        try {
            const stats = await window.api.getStats();
            this.updateStatsUI(stats);
        } catch (error) {
            console.error('Failed to update stats:', error);
        }
    }

    /**
     * Update stats UI
     */
    updateStatsUI(stats) {
        document.getElementById('stat-total').textContent = this.formatNumber(stats.total_tokens);
        document.getElementById('stat-bonded').textContent = this.formatNumber(stats.bonded_tokens);
        document.getElementById('stat-avg-vol').textContent = this.formatVolume(stats.average_volume_24h);
    }

    /**
     * Update tab counts
     */
    updateTabCounts() {
        document.getElementById('bonded-count').textContent = this.bondedTokens.length;
        document.getElementById('volume-count').textContent = this.volumeTokens.length;
    }

    /**
     * Handle new bond event
     */
    handleNewBond(data) {
        // Show notification
        window.notifications.showNewBond(data);

        // Show toast
        this.showToast('New Bond!', `${data.name} (${data.symbol}) has graduated`, 'bond');

        // Add to list and re-render if on bonded tab
        this.bondedTokens.unshift(data);
        this.updateTabCounts();

        if (this.currentTab === 'bonded') {
            this.prependTokenCard(data, true);
        }
    }

    /**
     * Handle high volume event
     */
    handleHighVolume(data) {
        window.notifications.showHighVolume(data);
        this.showToast('High Volume', `${data.name} is trending`, 'volume');

        // Update volume list
        const existing = this.volumeTokens.findIndex(t => t.mint_address === data.mint_address);
        if (existing >= 0) {
            this.volumeTokens[existing] = data;
        } else {
            this.volumeTokens.unshift(data);
        }

        this.updateTabCounts();

        if (this.currentTab === 'volume') {
            this.renderTokens();
        }
    }

    /**
     * Render loading state
     */
    renderLoading() {
        this.grid.innerHTML = `
            <div class="loading-state">
                <div class="loader"></div>
                <span>SCANNING BLOCKCHAIN...</span>
            </div>
        `;
    }

    /**
     * Render error state
     */
    renderError() {
        this.grid.innerHTML = `
            <div class="empty-state">
                <div class="empty-icon">⚠</div>
                <p>Failed to connect to server</p>
                <button onclick="app.loadData()" class="retry-btn">Retry</button>
            </div>
        `;
    }

    /**
     * Render tokens based on current tab
     */
    renderTokens() {
        // If 7D filter is active, show high mcap tokens instead
        if (this.filter7d) {
            this.renderHighMcapTokens();
            return;
        }

        const tokens = this.currentTab === 'bonded' ? this.bondedTokens : this.volumeTokens;

        if (tokens.length === 0) {
            this.grid.innerHTML = `
                <div class="empty-state">
                    <div class="empty-icon">◇</div>
                    <p>No tokens found yet</p>
                    <p style="font-size: 0.8rem; margin-top: 8px;">Waiting for data...</p>
                </div>
            `;
            return;
        }

        this.grid.innerHTML = tokens.map((token, index) =>
            this.createTokenCard(token, index)
        ).join('');

        // Add click handlers
        this.grid.querySelectorAll('.token-card').forEach(card => {
            card.addEventListener('click', (e) => {
                // Don't trigger on link clicks
                if (e.target.closest('.community-link') || e.target.closest('.token-mint')) {
                    return;
                }
                const mint = card.dataset.mint;
                const token = tokens.find(t => t.mint_address === mint);
                if (token) this.openModal(token);
            });
        });

        // Add copy handlers for mint addresses
        this.grid.querySelectorAll('.token-mint').forEach(el => {
            el.addEventListener('click', (e) => {
                e.stopPropagation();
                this.copyToClipboard(el.dataset.mint);
                el.textContent = 'Copied!';
                setTimeout(() => {
                    el.textContent = el.dataset.mint.slice(0, 4) + '...' + el.dataset.mint.slice(-4);
                }, 1000);
            });
        });
    }

    /**
     * Render high market cap tokens from last 7 days
     */
    renderHighMcapTokens() {
        const tokens = this.highMcapTokens;

        if (tokens.length === 0) {
            this.grid.innerHTML = `
                <div class="empty-state">
                    <div class="empty-icon">💎</div>
                    <p>No tokens with $69K+ market cap in last 7 days</p>
                    <p style="font-size: 0.8rem; margin-top: 8px;">Check back soon...</p>
                </div>
            `;
            return;
        }

        this.grid.innerHTML = tokens.map((token, index) =>
            this.createHighMcapTokenCard(token, index)
        ).join('');

        // Add click handlers
        this.grid.querySelectorAll('.token-card').forEach(card => {
            card.addEventListener('click', (e) => {
                if (e.target.closest('.community-link') || e.target.closest('.token-mint')) {
                    return;
                }
                const mint = card.dataset.mint;
                const token = tokens.find(t => t.mint_address === mint);
                if (token) this.openModal(token);
            });
        });

        // Add copy handlers for mint addresses
        this.grid.querySelectorAll('.token-mint').forEach(el => {
            el.addEventListener('click', (e) => {
                e.stopPropagation();
                this.copyToClipboard(el.dataset.mint);
                el.textContent = 'Copied!';
                setTimeout(() => {
                    el.textContent = el.dataset.mint.slice(0, 4) + '...' + el.dataset.mint.slice(-4);
                }, 1000);
            });
        });
    }

    /**
     * Create high market cap token card HTML
     */
    createHighMcapTokenCard(token, index) {
        const communities = token.communities || [];
        const delay = index * 0.05;

        return `
            <div class="token-card"
                 data-mint="${token.mint_address}"
                 style="animation-delay: ${delay}s">
                <div class="card-header">
                    ${token.image_url
                        ? `<img src="${token.image_url}" alt="${token.name}" class="token-image" onerror="this.classList.add('placeholder'); this.outerHTML='<div class=\\'token-image placeholder\\'>◇</div>'">`
                        : '<div class="token-image placeholder">◇</div>'
                    }
                    <div class="token-info">
                        <div class="token-name">${this.escapeHtml(token.name || 'Unknown')}</div>
                        <div class="token-symbol">$${this.escapeHtml(token.symbol || '???')}</div>
                    </div>
                    <span class="token-badge high-mcap">
                        $${this.formatMarketCap(token.market_cap)}
                    </span>
                </div>

                <div class="card-stats">
                    <div class="card-stat">
                        <div class="card-stat-value highlight">${this.formatNumber(token.holder_count)}</div>
                        <div class="card-stat-label">Holders</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${this.formatNumber(token.unique_traders_24h)}</div>
                        <div class="card-stat-label">Traders 24h</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${this.formatVolume(token.volume_1h)}</div>
                        <div class="card-stat-label">Vol 1h</div>
                    </div>
                </div>

                <div class="community-links">
                    ${communities.length > 0
                        ? communities.slice(0, 4).map(c => this.createCommunityLink(c)).join('')
                        : '<span class="no-communities">No communities found</span>'
                    }
                </div>

                <div class="card-footer">
                    <span class="token-time">${this.formatTime(token.created_at)}</span>
                    <span class="token-mint" data-mint="${token.mint_address}">
                        ${token.mint_address.slice(0, 4)}...${token.mint_address.slice(-4)}
                    </span>
                </div>
            </div>
        `;
    }

    /**
     * Prepend a single token card (for real-time updates)
     */
    prependTokenCard(token, highlight = false) {
        const tempDiv = document.createElement('div');
        tempDiv.innerHTML = this.createTokenCard(token, 0, highlight);
        const card = tempDiv.firstElementChild;

        // Add click handler
        card.addEventListener('click', () => this.openModal(token));

        // Add to grid
        const firstChild = this.grid.querySelector('.token-card, .empty-state, .loading-state');
        if (firstChild) {
            this.grid.insertBefore(card, firstChild);
        } else {
            this.grid.appendChild(card);
        }

        // Remove empty/loading state if present
        const emptyState = this.grid.querySelector('.empty-state, .loading-state');
        if (emptyState) emptyState.remove();
    }

    /**
     * Create token card HTML
     */
    createTokenCard(token, index, highlight = false) {
        const isBonded = this.currentTab === 'bonded';
        const communities = token.communities || [];
        const delay = index * 0.05;

        return `
            <div class="token-card ${highlight ? 'new-bond' : ''}"
                 data-mint="${token.mint_address}"
                 style="animation-delay: ${delay}s">
                <div class="card-header">
                    ${token.image_url
                        ? `<img src="${token.image_url}" alt="${token.name}" class="token-image" onerror="this.classList.add('placeholder'); this.outerHTML='<div class=\\'token-image placeholder\\'>◇</div>'">`
                        : '<div class="token-image placeholder">◇</div>'
                    }
                    <div class="token-info">
                        <div class="token-name">${this.escapeHtml(token.name || 'Unknown')}</div>
                        <div class="token-symbol">$${this.escapeHtml(token.symbol || '???')}</div>
                    </div>
                    <span class="token-badge ${isBonded ? 'bonded' : 'high-volume'}">
                        ${isBonded ? 'BONDED' : 'TRENDING'}
                    </span>
                </div>

                <div class="card-stats">
                    <div class="card-stat">
                        <div class="card-stat-value highlight">${this.formatNumber(token.holder_count)}</div>
                        <div class="card-stat-label">Holders</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${this.formatNumber(token.unique_traders_24h)}</div>
                        <div class="card-stat-label">Traders 24h</div>
                    </div>
                    <div class="card-stat">
                        <div class="card-stat-value">${this.formatVolume(token.volume_1h)}</div>
                        <div class="card-stat-label">Vol 1h</div>
                    </div>
                </div>

                <div class="community-links">
                    ${communities.length > 0
                        ? communities.slice(0, 4).map(c => this.createCommunityLink(c)).join('')
                        : '<span class="no-communities">No communities found</span>'
                    }
                </div>

                <div class="card-footer">
                    <span class="token-time">${this.formatTime(isBonded ? token.bonded_at : token.created_at)}</span>
                    <span class="token-mint" data-mint="${token.mint_address}">
                        ${token.mint_address.slice(0, 4)}...${token.mint_address.slice(-4)}
                    </span>
                </div>
            </div>
        `;
    }

    /**
     * Create community link HTML
     */
    createCommunityLink(community) {
        const icons = {
            twitter: '𝕏',
            telegram: '✈',
            discord: '💬',
            website: '🌐'
        };

        const icon = icons[community.platform] || '🔗';
        const memberText = community.member_count
            ? `<span class="member-count">${this.formatNumber(community.member_count)}</span>`
            : '';

        return `
            <a href="${this.escapeHtml(community.url)}"
               target="_blank"
               rel="noopener noreferrer"
               class="community-link ${community.platform}"
               onclick="event.stopPropagation()">
                <span class="link-icon">${icon}</span>
                ${memberText}
            </a>
        `;
    }

    /**
     * Open token modal
     */
    openModal(token) {
        const communities = token.communities || [];

        this.modalBody.innerHTML = `
            <div class="modal-header">
                ${token.image_url
                    ? `<img src="${token.image_url}" alt="${token.name}" class="modal-token-image">`
                    : '<div class="modal-token-image" style="display:flex;align-items:center;justify-content:center;font-size:2rem;color:var(--text-muted)">◇</div>'
                }
                <div class="modal-token-info">
                    <h2>${this.escapeHtml(token.name || 'Unknown Token')}</h2>
                    <div class="symbol">$${this.escapeHtml(token.symbol || '???')}</div>
                    <span class="token-badge ${token.is_bonded ? 'bonded' : 'high-volume'}">
                        ${token.is_bonded ? 'BONDED' : 'ACTIVE'}
                    </span>
                </div>
            </div>

            <div class="modal-stats">
                <div class="modal-stat">
                    <div class="modal-stat-value">${this.formatNumber(token.holder_count)}</div>
                    <div class="modal-stat-label">Holders</div>
                </div>
                <div class="modal-stat">
                    <div class="modal-stat-value">${this.formatNumber(token.unique_traders_24h)}</div>
                    <div class="modal-stat-label">Unique Traders 24h</div>
                </div>
                <div class="modal-stat">
                    <div class="modal-stat-value">${this.formatVolume(token.volume_1h)}</div>
                    <div class="modal-stat-label">Volume 1h</div>
                </div>
                <div class="modal-stat">
                    <div class="modal-stat-value">${this.formatTime(token.created_at)}</div>
                    <div class="modal-stat-label">Created</div>
                </div>
            </div>

            ${token.description ? `
                <div class="modal-section">
                    <h3>Description</h3>
                    <p class="modal-description">${this.escapeHtml(token.description)}</p>
                </div>
            ` : ''}

            <div class="modal-section">
                <h3>Communities</h3>
                <div class="modal-communities">
                    ${communities.length > 0
                        ? communities.map(c => this.createCommunityLink(c)).join('')
                        : '<span class="no-communities">No communities found yet</span>'
                    }
                </div>
            </div>

            <div class="modal-section">
                <h3>Contract Address</h3>
                <div class="modal-mint">
                    <span>${token.mint_address}</span>
                    <button class="copy-btn" onclick="app.copyToClipboard('${token.mint_address}'); this.textContent='Copied!'">
                        Copy
                    </button>
                </div>
            </div>

            <div class="modal-section">
                <h3>Quick Links</h3>
                <div class="modal-communities">
                    <a href="https://pump.fun/${token.mint_address}" target="_blank" class="community-link">
                        <span class="link-icon">🎯</span> Pump.fun
                    </a>
                    <a href="https://birdeye.so/token/${token.mint_address}?chain=solana" target="_blank" class="community-link">
                        <span class="link-icon">🦅</span> Birdeye
                    </a>
                    <a href="https://dexscreener.com/solana/${token.mint_address}" target="_blank" class="community-link">
                        <span class="link-icon">📊</span> DexScreener
                    </a>
                    <a href="https://solscan.io/token/${token.mint_address}" target="_blank" class="community-link">
                        <span class="link-icon">🔍</span> Solscan
                    </a>
                </div>
            </div>
        `;

        this.modal.classList.add('active');
        document.body.style.overflow = 'hidden';
    }

    /**
     * Close modal
     */
    closeModal() {
        this.modal.classList.remove('active');
        document.body.style.overflow = '';
    }

    /**
     * Show toast notification
     */
    showToast(title, message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = 'toast';
        toast.innerHTML = `
            <span class="toast-icon">${type === 'bond' ? '⬡' : '▲'}</span>
            <div class="toast-content">
                <div class="toast-title">${title}</div>
                <div class="toast-message">${message}</div>
            </div>
            <button class="toast-close">&times;</button>
        `;

        toast.querySelector('.toast-close').addEventListener('click', () => {
            toast.remove();
        });

        this.toastContainer.appendChild(toast);

        // Auto remove after 5 seconds
        setTimeout(() => {
            if (toast.parentNode) {
                toast.style.opacity = '0';
                toast.style.transform = 'translateX(100px)';
                setTimeout(() => toast.remove(), 300);
            }
        }, 5000);
    }

    /**
     * Copy text to clipboard
     */
    async copyToClipboard(text) {
        try {
            await navigator.clipboard.writeText(text);
        } catch (error) {
            // Fallback for older browsers
            const textarea = document.createElement('textarea');
            textarea.value = text;
            document.body.appendChild(textarea);
            textarea.select();
            document.execCommand('copy');
            document.body.removeChild(textarea);
        }
    }

    // Utility functions
    formatNumber(num) {
        if (num === null || num === undefined) return '0';
        if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
        if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
        return num.toString();
    }

    formatVolume(vol) {
        if (vol === null || vol === undefined) return '0 SOL';
        return parseFloat(vol).toFixed(2) + ' SOL';
    }

    formatMarketCap(mcap) {
        if (mcap === null || mcap === undefined) return '0';
        mcap = parseFloat(mcap);
        if (mcap >= 1000000) return (mcap / 1000000).toFixed(1) + 'M';
        if (mcap >= 1000) return (mcap / 1000).toFixed(1) + 'K';
        return mcap.toFixed(0);
    }

    formatTime(dateStr) {
        if (!dateStr) return 'Unknown';
        const date = new Date(dateStr);
        const now = new Date();
        const diff = now - date;

        const minutes = Math.floor(diff / 60000);
        const hours = Math.floor(diff / 3600000);
        const days = Math.floor(diff / 86400000);

        if (minutes < 1) return 'Just now';
        if (minutes < 60) return `${minutes}m ago`;
        if (hours < 24) return `${hours}h ago`;
        return `${days}d ago`;
    }

    escapeHtml(str) {
        if (!str) return '';
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }
}

// Initialize app
const app = new PumpTracker();
