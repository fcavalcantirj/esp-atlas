import { createServer } from "node:http";
import { firmware, orderedFirmware, board, guide, intent, build, boardDetail, flashRecipe, flashManifest, boardLonely, boardAlone, boardWithGuide, boardUncitedGuide, boardLab, labRecipe, buyFixtureBoard } from "./catalog.mjs";
// Home card marks (site-360 leftovers S2b): a pinned repository SVG (the browser test serves its bytes) and an emoji.
// A logo the API would refuse (no source row) never reaches /examples, so the fixture has none of those.
const EXAMPLE_LOGOS = {
  "fixture-00": { kind: "file", url: `https://raw.githubusercontent.com/fixture/repo/${"a".repeat(40)}/logo.svg`, sha: "a".repeat(40) },
  "fixture-02": { kind: "emoji", emoji: "\u{1F988}", sha: "a".repeat(40) },
};
const facets = Object.fromEntries(["type", "vendor_or_brand", "form_factor", "wifi_standard", "price_tier", "soc_ref", "wifi_bands", "ieee802154_protocols", "psram_min", "flash_min"].map(k => [k, []]));
createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1:8766");
  res.setHeader("Content-Type", "application/json");
  res.setHeader("Access-Control-Allow-Origin", "http://127.0.0.1:4186");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");
  if (req.method === "OPTIONS") { res.end(); return; }
  const path = url.pathname;
  const payload = path === "/firmware" ? { results: orderedFirmware(url.searchParams.get("sort")), total: firmware.length }
    : path === "/examples" ? { results: firmware.map(f => ({ kind: "firmware", id: f.id, firmware: f.id, label: f.name, name: f.name, description: f.id === "fixture-02" ? undefined : "Multi-tool · wifi", group: "run-firmware", count: f.boards, stars: f.popularity.stars, forks: f.popularity.forks, as_of: f.popularity.as_of, github_as_of: f.popularity.github_as_of, ...(EXAMPLE_LOGOS[f.id] ? { logo: EXAMPLE_LOGOS[f.id] } : {}) })) }
    : path === "/facets" ? facets : path === "/intent" ? intent : path.startsWith("/run/") ? guide : path === "/build" ? build
    : ["/wizard", "/search", "/parts"].includes(path) ? { results: [board] }
    // the /firmware index's filters (FirmwareFilters) read GET /firmware/facets; without this route it fell into the
    // /firmware/<id> lookup below, answered {}, and the index crashed on facets.boards (2026-11-30)
    : path === "/firmware/facets" ? { boards: [{ id: "fixture-board", name: "Fixture board", count: firmware.length }],
                                      socs: [{ id: "esp32", count: firmware.length }], categories: [], capabilities: [],
                                      catalog_total: firmware.length }
    : path.startsWith("/firmware/") ? firmware.find(f => f.id === path.split("/").pop())
    : path === "/parts/fixture-board" ? boardDetail
    : path === "/parts/fixture-board-lonely" ? boardLonely
    : path === "/parts/fixture-board-alone" ? boardAlone
    : path === "/recipes" && !url.searchParams.get("board") && !url.searchParams.get("firmware") ? { results: [flashRecipe] }
    : path === "/parts/fixture-board-guide" ? boardWithGuide
    : path === "/parts/fixture-board-uncited" ? boardUncitedGuide
    : path === "/recipes" && url.searchParams.get("board") === "fixture-board" ? { results: [flashRecipe] }
    : path === "/parts/fixture-board-lab" ? boardLab
    : path === "/recipes" && url.searchParams.get("board") === "fixture-board-lab" ? { results: [labRecipe] }
    : path === "/recipes" && url.searchParams.get("firmware") === flashRecipe.firmware ? { results: [flashRecipe] }
    : path === `/manifest/${flashRecipe.id}.json` ? flashManifest
    : path === "/buy/fixture-board" ? buyFixtureBoard
    // GET /boards/boot feeds the connect troubleshooter's board picker (/debug and the flash rail's recovery panel).
    : path === "/boards/boot" ? [{ id: "fixture-board", name: "Fixture board", usb_serial: "ch340",
                                   download_mode: { mode: "manual", steps: "Hold FIXTURE-BOOT, tap RESET, then release FIXTURE-BOOT" } }]
    : path.startsWith("/buy/") ? { board: path.split("/").pop(), entries: [] }
    : path === "/status" ? { status: "operational" } : { results: [] };
  res.end(JSON.stringify(payload ?? {}));
}).listen(8766, "127.0.0.1");
