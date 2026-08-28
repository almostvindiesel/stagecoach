function stageCoach() {
  return {
    step: 1,
    stepLabels: ['Lineup', 'Tastes', 'Match', 'Recommendations'],
    festivalUrl: '',
    artists: [],
    rankedArtists: [],
    playlistUrl: '',
    loading: false,
    error: '',
    spotifyConnected: false,

    init() {
      const params = new URLSearchParams(window.location.search);
      if (params.get('spotify') === 'connected') {
        // Clear the query param without reloading
        window.history.replaceState({}, '', '/');
        this.spotifyConnected = true;
        // Restore artists from session if we already scraped
        this.loadSession();
        this.step = 2;
      }
    },

    async loadSession() {
      try {
        const res = await fetch('/api/session', { credentials: 'include' });
        if (res.ok) {
          const data = await res.json();
          if (data.festival_artists?.length) {
            this.artists = data.festival_artists;
          }
        }
      } catch (_) {}
    },

    async submitUrl() {
      if (!this.festivalUrl) return;
      this.loading = true;
      this.error = '';
      this.artists = [];

      try {
        const res = await fetch('/api/scrape', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          credentials: 'include',
          body: JSON.stringify({ url: this.festivalUrl }),
        });
        const data = await res.json();
        if (!res.ok) {
          this.error = data.detail || `Error ${res.status}: Failed to extract lineup.`;
          return;
        }
        this.artists = data.artists;
      } catch (_) {
        this.error = 'Network error — could not reach the server.';
      } finally {
        this.loading = false;
      }
    },

    async runAnalysis() {
      this.loading = true;
      this.error = '';

      try {
        const res = await fetch('/api/analyze', {
          method: 'POST',
          credentials: 'include',
        });
        const data = await res.json();
        if (!res.ok) {
          this.error = data.detail || `Error ${res.status}: Analysis failed.`;
          return;
        }
        this.rankedArtists = data.artists;
        this.step = 3;
      } catch (_) {
        this.error = 'Network error — could not reach the server.';
      } finally {
        this.loading = false;
      }
    },

    async createPlaylist() {
      this.loading = true;
      this.error = '';

      try {
        const res = await fetch('/api/playlist', {
          method: 'POST',
          credentials: 'include',
        });
        const data = await res.json();
        if (!res.ok) {
          this.error = data.detail || `Error ${res.status}: Playlist creation failed.`;
          return;
        }
        this.playlistUrl = data.playlist_url;
        this.step = 4;
      } catch (_) {
        this.error = 'Network error — could not reach the server.';
      } finally {
        this.loading = false;
      }
    },

    reset() {
      this.step = 1;
      this.artists = [];
      this.rankedArtists = [];
      this.playlistUrl = '';
      this.error = '';
      this.spotifyConnected = false;
      this.festivalUrl = '';
    },
  };
}
