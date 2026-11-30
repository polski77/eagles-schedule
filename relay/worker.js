// Plan B: a free Cloudflare Worker that hands the sign its images over plain
// http. Only needed if the Glance won't show the raw.githubusercontent.com
// links (GitHub serves https only; Glance's docs say the sign fetches over
// plain http). The images still live in your GitHub repo - this just relays
// them. Setup steps are in README.md under "Plan B".
//
// The sign then uses these links (your Worker's own address in place of the
// example):
//   http://eagles-sign.YOUR-ACCOUNT.workers.dev/title.png
//   http://eagles-sign.YOUR-ACCOUNT.workers.dev/scores.png
//   http://eagles-sign.YOUR-ACCOUNT.workers.dev/upcoming.png

const REPO = "YOUR-GITHUB-NAME/eagles-schedule"; // <- change to your GitHub name/repo

// Only these three files are passed through, so the Worker can't be used to
// fetch anything else.
const PAGES = ["title.png", "scores.png", "upcoming.png"];

export default {
  async fetch(request) {
    const name = new URL(request.url).pathname.replace(/^\/+/, "");
    if (!PAGES.includes(name)) {
      return new Response("Not found", { status: 404 });
    }
    const src = `https://raw.githubusercontent.com/${REPO}/main/images/${name}`;
    const upstream = await fetch(src, { cf: { cacheTtl: 300, cacheEverything: true } });
    if (!upstream.ok) {
      return new Response("Image not available", { status: 502 });
    }
    return new Response(upstream.body, {
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=300",
      },
    });
  },
};
