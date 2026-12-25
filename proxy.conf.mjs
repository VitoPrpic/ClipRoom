// Samo za "npm start". Python očekuje da Origin odgovara poslužitelju na portu 8765.
const backend = 'http://127.0.0.1:8765';
const localHosts = ['127.0.0.1:4200', 'localhost:4200'];

export default {
  '/api/**': {
    target: backend,
    changeOrigin: true,
    timeout: 480_000,
    proxyTimeout: 480_000,
    bypass(req) {
      // Proslijedi POST samo ako je nastao na našoj lokalnoj Angular stranici.
      if (req.method === 'POST') {
        const { host, origin } = req.headers;
        if (!localHosts.includes(host) || origin !== 'http://' + host) return false;
        req.headers.origin = backend;
      }
    },
  },
};
