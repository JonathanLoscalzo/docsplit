// Public origin of this app. Behind a dev server or a proxy, `request.url` can report another host
// (e.g. localhost instead of 127.0.0.1) and the redirect would land where the session cookie isn't.
export const siteUrl = (request: Request) => process.env.NEXT_PUBLIC_SITE_URL ?? new URL(request.url).origin;
