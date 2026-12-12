self.addEventListener('install', () => {
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener('push', (event) => {
  if (!event.data) return;
  try {
    const data = event.data.json();
    event.waitUntil(
      self.registration.showNotification(data.title || 'Website Traker Alert', {
        body: data.message || 'New website activity received.',
        icon: '/favicon.svg',
      })
    );
  } catch {
    // ignore malformed push payload
  }
});
