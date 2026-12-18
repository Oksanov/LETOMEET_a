self.addEventListener('push', event => {
  const message = event.data?.json();
  if (!message) return;
  event.waitUntil(self.registration.showNotification(message.title, {
    body: message.body, tag: message.tag, data: {url: message.url}
  }));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const path = event.notification.data?.url;
  if (typeof path !== 'string' || !/^\/events\/\d+$/.test(path)) return;
  event.waitUntil(clients.openWindow(new URL(path, self.location.origin).href));
});
