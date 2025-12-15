/**
 * API Client for Pump Tracker Backend
 */

const API_BASE = window.location.origin + '/api';

const api = {
    /**
     * Get recently bonded tokens
     * @param {number} limit - Max tokens to return
     * @param {number|null} hours - Filter to last N hours (e.g., 24 for last 24h)
     */
    async getBondedTokens(limit = 50, hours = null) {
        let url = `${API_BASE}/tokens/bonded?limit=${limit}`;
        if (hours) url += `&hours=${hours}`;
        const response = await fetch(url);
        if (!response.ok) throw new Error('Failed to fetch bonded tokens');
        return response.json();
    },

    /**
     * Get high volume tokens
     */
    async getHighVolumeTokens(limit = 50) {
        const response = await fetch(`${API_BASE}/tokens/high-volume?limit=${limit}`);
        if (!response.ok) throw new Error('Failed to fetch high volume tokens');
        return response.json();
    },

    /**
     * Get high market cap tokens from last 7 days (> $68,999)
     */
    async getHighMcapTokens7d(limit = 50) {
        const response = await fetch(`${API_BASE}/tokens/high-mcap-7d?limit=${limit}`);
        if (!response.ok) throw new Error('Failed to fetch high mcap tokens');
        return response.json();
    },

    /**
     * Get specific token by mint address
     */
    async getToken(mintAddress) {
        const response = await fetch(`${API_BASE}/tokens/${mintAddress}`);
        if (!response.ok) throw new Error('Token not found');
        return response.json();
    },

    /**
     * Get communities for a token
     */
    async getTokenCommunities(mintAddress) {
        const response = await fetch(`${API_BASE}/tokens/${mintAddress}/communities`);
        if (!response.ok) throw new Error('Failed to fetch communities');
        return response.json();
    },

    /**
     * Get dashboard stats
     */
    async getStats() {
        const response = await fetch(`${API_BASE}/stats`);
        if (!response.ok) throw new Error('Failed to fetch stats');
        return response.json();
    },

    /**
     * Health check
     */
    async healthCheck() {
        const response = await fetch(`${API_BASE}/health`);
        return response.ok;
    }
};

// Export for use in other modules
window.api = api;
