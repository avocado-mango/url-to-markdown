/**
 * Study 1 (N=100): Capture 50 SaaS landing pages + 50 Fortune 500 company homepages
 * using url-to-markdown's official browser.mjs + layout.mjs pipeline.
 * Runs with controlled concurrency (4 workers) and skips WAF/bot-challenge pages
 * until exactly 50 SaaS + 50 Fortune 500 = 100 clean captures are collected.
 *
 * Usage: node research/scripts/capture_corpus_100.mjs
 */
import { mkdir, writeFile, readFile, rm } from "node:fs/promises";
import { existsSync } from "node:fs";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { join, resolve } from "node:path";
import { withPage, resize } from "../../skills/url-to-markdown/scripts/browser.mjs";

const run = promisify(execFile);
const ROOT = resolve(import.meta.dirname, "../..");
const LAYOUT_SCRIPT = join(ROOT, "skills/url-to-markdown/scripts/layout.mjs");
const CORPUS_DIR = join(ROOT, "research/corpus_100");
const TARGET_PER_GROUP = 50;
const CONCURRENCY = 4;

const SAAS_CANDIDATES = [
  ["stripe", "https://stripe.com/"],
  ["linear", "https://linear.app/"],
  ["vercel", "https://vercel.com/"],
  ["supabase", "https://supabase.com/"],
  ["notion", "https://www.notion.com/"],
  ["figma", "https://www.figma.com/"],
  ["slack", "https://slack.com/"],
  ["dropbox", "https://www.dropbox.com/"],
  ["asana", "https://asana.com/"],
  ["monday", "https://monday.com/"],
  ["hubspot", "https://www.hubspot.com/"],
  ["zendesk", "https://www.zendesk.com/"],
  ["intercom", "https://www.intercom.com/"],
  ["datadog", "https://www.datadoghq.com/"],
  ["sentry", "https://sentry.io/"],
  ["cloudflare", "https://www.cloudflare.com/"],
  ["netlify", "https://www.netlify.com/"],
  ["render", "https://render.com/"],
  ["railway", "https://railway.com/"],
  ["flyio", "https://fly.io/"],
  ["planetscale", "https://planetscale.com/"],
  ["neon", "https://neon.tech/"],
  ["upstash", "https://upstash.com/"],
  ["resend", "https://resend.com/"],
  ["posthog", "https://posthog.com/"],
  ["amplitude", "https://amplitude.com/"],
  ["mixpanel", "https://mixpanel.com/"],
  ["segment", "https://segment.com/"],
  ["twilio", "https://www.twilio.com/"],
  ["auth0", "https://auth0.com/"],
  ["clerk", "https://clerk.com/"],
  ["okta", "https://www.okta.com/"],
  ["airtable", "https://www.airtable.com/"],
  ["coda", "https://coda.io/"],
  ["clickup", "https://clickup.com/"],
  ["miro", "https://miro.com/"],
  ["loom", "https://www.loom.com/"],
  ["calendly", "https://calendly.com/"],
  ["webflow", "https://webflow.com/"],
  ["framer", "https://www.framer.com/"],
  ["contentful", "https://www.contentful.com/"],
  ["sanity", "https://www.sanity.io/"],
  ["algolia", "https://www.algolia.com/"],
  ["elastic", "https://www.elastic.co/"],
  ["mongodb", "https://www.mongodb.com/"],
  ["redis", "https://redis.io/"],
  ["confluent", "https://www.confluent.io/"],
  ["snowflake", "https://www.snowflake.com/"],
  ["databricks", "https://www.databricks.com/"],
  ["dbt", "https://www.getdbt.com/"],
  ["fivetran", "https://www.fivetran.com/"],
  ["rettool", "https://retool.com/"],
  ["zapier", "https://zapier.com/"],
  ["make", "https://www.make.com/"],
  ["n8n", "https://n8n.io/"],
  ["postman", "https://www.postman.com/"],
  ["gitlab", "https://about.gitlab.com/"],
  ["github", "https://github.com/"],
  ["bitbucket", "https://bitbucket.org/"],
  ["circleci", "https://circleci.com/"],
  ["launchdarkly", "https://launchdarkly.com/"],
  ["pagerduty", "https://www.pagerduty.com/"],
  ["grafana", "https://grafana.com/"],
  ["newrelic", "https://newrelic.com/"],
  ["hashicorp", "https://www.hashicorp.com/"],
  ["tailscale", "https://tailscale.com/"],
  ["1password", "https://1password.com/"],
  ["bitwarden", "https://bitwarden.com/"],
  ["raycast", "https://www.raycast.com/"],
  ["mintlify", "https://mintlify.com/"],
  ["calcom", "https://cal.com/"],
  ["dubco", "https://dub.co/"],
];

const F500_CANDIDATES = [
  ["apple", "https://www.apple.com/"],
  ["microsoft", "https://www.microsoft.com/en-us/"],
  ["alphabet", "https://abc.xyz/"],
  ["nvidia", "https://www.nvidia.com/en-us/"],
  ["meta", "https://about.meta.com/"],
  ["berkshire", "https://www.berkshirehathaway.com/"],
  ["jpmorgan", "https://www.jpmorganchase.com/"],
  ["visa", "https://usa.visa.com/"],
  ["mastercard", "https://www.mastercard.us/en-us.html"],
  ["cisco", "https://www.cisco.com/"],
  ["oracle", "https://www.oracle.com/"],
  ["ibm", "https://www.ibm.com/"],
  ["intel", "https://www.intel.com/"],
  ["amd", "https://www.amd.com/en.html"],
  ["qualcomm", "https://www.qualcomm.com/"],
  ["broadcom", "https://www.broadcom.com/"],
  ["salesforce", "https://www.salesforce.com/"],
  ["adobe", "https://www.adobe.com/"],
  ["intuit", "https://www.intuit.com/"],
  ["servicenow", "https://www.servicenow.com/"],
  ["workday", "https://www.workday.com/"],
  ["paypal", "https://www.paypal.com/us/home"],
  ["goldmansachs", "https://www.goldmansachs.com/"],
  ["morganstanley", "https://www.morganstanley.com/"],
  ["blackrock", "https://www.blackrock.com/corporate"],
  ["citigroup", "https://www.citigroup.com/global"],
  ["wellsfargo", "https://www.wellsfargo.com/"],
  ["bankofamerica", "https://about.bankofamerica.com/en"],
  ["amex", "https://www.americanexpress.com/"],
  ["exxonmobil", "https://corporate.exxonmobil.com/"],
  ["chevron", "https://www.chevron.com/"],
  ["conocophillips", "https://www.conocophillips.com/"],
  ["jnj", "https://www.jnj.com/"],
  ["pfizer", "https://www.pfizer.com/"],
  ["merck", "https://www.merck.com/"],
  ["abbvie", "https://www.abbvie.com/"],
  ["lilly", "https://www.lilly.com/"],
  ["amgen", "https://www.amgen.com/"],
  ["unitedhealth", "https://www.unitedhealthgroup.com/"],
  ["cvshealth", "https://www.cvshealth.com/"],
  ["pg", "https://us.pg.com/"],
  ["cocacola", "https://www.coca-colacompany.com/"],
  ["pepsico", "https://www.pepsico.com/"],
  ["nike", "https://about.nike.com/en"],
  ["starbucks", "https://about.starbucks.com/"],
  ["mcdonalds", "https://corporate.mcdonalds.com/corpmcd.html"],
  ["walmart", "https://corporate.walmart.com/"],
  ["target", "https://corporate.target.com/"],
  ["homedepot", "https://corporate.homedepot.com/"],
  ["costco", "https://www.costco.com/"],
  ["ford", "https://corporate.ford.com/home.html"],
  ["gm", "https://www.gm.com/"],
  ["tesla", "https://www.tesla.com/"],
  ["boeing", "https://www.boeing.com/"],
  ["lockheed", "https://www.lockheedmartin.com/"],
  ["rtx", "https://www.rtx.com/"],
  ["geaerospace", "https://www.geaerospace.com/"],
  ["caterpillar", "https://www.caterpillar.com/"],
  ["deere", "https://www.deere.com/en/"],
  ["honeywell", "https://www.honeywell.com/us/en"],
  ["3m", "https://www.3m.com/"],
  ["ups", "https://about.ups.com/us/en/home.html"],
  ["fedex", "https://www.fedex.com/en-us/about.html"],
  ["att", "https://about.att.com/"],
  ["verizon", "https://www.verizon.com/about/"],
  ["comcast", "https://corporate.comcast.com/"],
  ["disney", "https://thewaltdisneycompany.com/"],
  ["netflix", "https://about.netflix.com/en"],
  ["uber", "https://www.uber.com/us/en/about/"],
  ["airbnb", "https://news.airbnb.com/"],
  ["hp", "https://www.hp.com/us-en/home.html"],
  ["dell", "https://www.dell.com/en-us"],
  ["texasinst", "https://www.ti.com/"],
  ["appliedmat", "https://www.appliedmaterials.com/"],
  ["micron", "https://www.micron.com/"],
  ["elevance", "https://www.elevancehealth.com/"],
  ["cigna", "https://www.thecignagroup.com/"],
  ["humana", "https://www.humana.com/"],
  ["centene", "https://www.centene.com/"],
  ["cardinalhealth", "https://www.cardinalhealth.com/en.html"],
  ["mckesson", "https://www.mckesson.com/"],
  ["cencora", "https://www.cencora.com/"],
  ["abbott", "https://www.abbott.com/"],
  ["thermofisher", "https://www.thermofisher.com/us/en/home.html"],
  ["danaher", "https://www.danaher.com/"],
  ["bms", "https://www.bms.com/"],
  ["gilead", "https://www.gilead.com/"],
  ["regeneron", "https://www.regeneron.com/"],
  ["vertex", "https://www.vrtx.com/"],
  ["medtronic", "https://www.medtronic.com/en-us/index.html"],
  ["stryker", "https://www.stryker.com/us/en/index.html"],
  ["becton", "https://www.bd.com/en-us"],
  ["bostonsci", "https://www.bostonscientific.com/en-US/Home.html"],
  ["progressive", "https://www.progressive.com/"],
  ["allstate", "https://www.allstate.com/"],
  ["travelers", "https://www.travelers.com/"],
  ["chubb", "https://www.chubb.com/us-en/"],
  ["metlife", "https://www.metlife.com/"],
  ["prudential", "https://www.prudential.com/"],
  ["aflac", "https://www.aflac.com/"],
  ["aig", "https://www.aig.com/"],
  ["marsh", "https://www.marshmclennan.com/"],
  ["capitalone", "https://www.capitalone.com/"],
  ["schwab", "https://www.schwab.com/"],
  ["usbank", "https://www.usbank.com/index.html"],
  ["pnc", "https://www.pnc.com/en/personal-banking.html"],
  ["truist", "https://www.truist.com/"],
  ["bnymellon", "https://www.bny.com/corporate/global/en.html"],
  ["statestreet", "https://www.statestreet.com/us/en/asset-manager"],
  ["fiserv", "https://www.fiserv.com/"],
  ["fis", "https://www.fisglobal.com/"],
  ["adp", "https://www.adp.com/"],
  ["spglobal", "https://www.spglobal.com/en"],
  ["moodys", "https://www.moodys.com/"],
  ["nextera", "https://www.nexteraenergy.com/"],
  ["dukeenergy", "https://www.duke-energy.com/home"],
  ["southern", "https://www.southerncompany.com/"],
  ["dominion", "https://www.dominionenergy.com/"],
  ["exelon", "https://www.exeloncorp.com/"],
  ["sempra", "https://www.sempra.com/"],
  ["valero", "https://www.valero.com/"],
  ["marathon", "https://www.marathonpetroleum.com/"],
  ["phillips66", "https://www.phillips66.com/"],
  ["slb", "https://www.slb.com/"],
  ["halliburton", "https://www.halliburton.com/"],
  ["eog", "https://www.eogresources.com/"],
  ["nucor", "https://nucor.com/"],
  ["dow", "https://www.dow.com/en-us.html"],
  ["dupont", "https://www.dupont.com/"],
  ["airproducts", "https://www.airproducts.com/"],
  ["ecolab", "https://www.ecolab.com/"],
  ["sherwin", "https://www.sherwin-williams.com/"],
  ["ppg", "https://www.ppg.com/"],
  ["mondelez", "https://www.mondelezinternational.com/"],
  ["kraftheinz", "https://www.kraftheinzcompany.com/"],
  ["generalmills", "https://www.generalmills.com/"],
  ["sysco", "https://www.sysco.com/"],
  ["tyson", "https://www.tysonfoods.com/"],
  ["adm", "https://www.adm.com/"],
  ["kimberlyclark", "https://www.kimberly-clark.com/en-us/"],
  ["colgate", "https://www.colgatepalmolive.com/en-us"],
  ["estee", "https://www.elcompanies.com/en"],
  ["unionpacific", "https://www.up.com/"],
  ["csx", "https://www.csx.com/"],
  ["norfolk", "https://www.norfolksouthern.com/"],
  ["delta", "https://news.delta.com/"],
  ["united", "https://www.united.com/en/us/newsroom"],
  ["marriott", "https://news.marriott.com/"],
  ["hilton", "https://stories.hilton.com/"],
  ["northrop", "https://www.northropgrumman.com/"],
  ["gd", "https://www.gd.com/"],
  ["l3harris", "https://www.l3harris.com/"],
  ["eaton", "https://www.eaton.com/us/en-us.html"],
  ["emerson", "https://www.emerson.com/en-us"],
  ["parker", "https://www.parker.com/us/en/home.html"],
  ["itw", "https://www.itw.com/"],
  ["cummins", "https://www.cummins.com/"],
  ["paccar", "https://www.paccar.com/"],
  ["waste", "https://www.wm.com/"],
  ["republic", "https://www.republicservices.com/"],
  ["autodesk", "https://www.autodesk.com/"],
  ["synopsys", "https://www.synopsys.com/"],
  ["cadence", "https://www.cadence.com/en_US/home.html"],
  ["cognizant", "https://www.cognizant.com/us/en"],
  ["accenture", "https://www.accenture.com/us-en"],
  ["cdw", "https://www.cdw.com/"],
  ["arrow", "https://www.arrow.com/"],
  ["jabil", "https://www.jabil.com/"],
  ["corning", "https://www.corning.com/worldwide/en.html"],
  ["analog", "https://www.analog.com/en/index.html"],
  ["lamresearch", "https://www.lamresearch.com/"],
  ["kla", "https://www.kla.com/"],
];

const BLOCKED_TITLES = /access denied|just a moment|attention required|verify you are human|403 forbidden|robot check|pardon our interruption|bot detection/i;

function discoverComponents(maxComponents) {
  function cssPath(el) {
    if (el.id && /^[A-Za-z_][A-Za-z0-9_-]*$/.test(el.id)) {
      const idSel = `#${el.id}`;
      try {
        if (document.querySelectorAll(idSel).length === 1) return idSel;
      } catch {}
    }
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur !== document.documentElement) {
      const tag = cur.tagName.toLowerCase();
      if (cur.id && /^[A-Za-z_][A-Za-z0-9_-]*$/.test(cur.id)) {
        const idSel = `#${cur.id}`;
        try {
          if (document.querySelectorAll(idSel).length === 1) {
            parts.unshift(idSel);
            break;
          }
        } catch {}
      }
      const parent = cur.parentElement;
      if (!parent) {
        parts.unshift(tag);
        break;
      }
      const sameTag = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
      if (sameTag.length === 1) {
        parts.unshift(tag);
      } else {
        const idx = sameTag.indexOf(cur) + 1;
        parts.unshift(`${tag}:nth-of-type(${idx})`);
      }
      cur = parent;
    }
    return parts.join(" > ");
  }

  const candidateSelectors = [
    "header", "nav", "main", "section", "article", "aside", "footer",
    "h1", "h2", "h3", "form", "button", "a[href]", "p", "ul", "figure", "div[id]",
  ];

  const seenEls = new Set();
  const picked = [];
  const usedNames = new Map();

  function makeName(el) {
    const tag = el.tagName.toLowerCase();
    const raw = (el.id || el.getAttribute("aria-label") || tag)
      .replace(/[^A-Za-z0-9]+/g, " ")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map(w => w.charAt(0).toUpperCase() + w.slice(1).toLowerCase())
      .join("");
    const base = raw || tag.toUpperCase();
    const count = (usedNames.get(base) || 0) + 1;
    usedNames.set(base, count);
    return count === 1 ? base : `${base}${count}`;
  }

  for (const sel of candidateSelectors) {
    for (const el of document.querySelectorAll(sel)) {
      if (picked.length >= maxComponents) break;
      if (seenEls.has(el)) continue;
      if (el === document.body || el === document.documentElement) continue;
      const rect = el.getBoundingClientRect();
      if (rect.width < 12 || rect.height < 12) continue;
      if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
      const path = cssPath(el);
      try {
        const matches = document.querySelectorAll(path);
        if (matches.length !== 1 || matches[0] !== el) continue;
      } catch {
        continue;
      }
      seenEls.add(el);
      picked.push([makeName(el), path]);
    }
    if (picked.length >= maxComponents) break;
  }

  const textOutline = picked.map(([name, path]) => {
    const el = document.querySelector(path);
    const txt = (el?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 140);
    return { name, tag: el?.tagName.toLowerCase(), text: txt };
  });

  return {
    title: document.title,
    html: document.documentElement.outerHTML,
    components: Object.fromEntries(picked),
    textOutline,
  };
}

async function captureOne(id, url, category) {
  const pageDir = join(CORPUS_DIR, id);
  const sourceDir = join(pageDir, "source");
  const compPath = join(pageDir, "components.json");

  // Resume support: skip if already captured cleanly
  if (existsSync(join(sourceDir, "layout.md")) && existsSync(join(sourceDir, "measurements.json")) && existsSync(join(pageDir, "raw.html"))) {
    const rawHtml = await readFile(join(pageDir, "raw.html"), "utf8");
    const comps = JSON.parse(await readFile(compPath, "utf8"));
    return {
      id, target: url, category, title: id,
      capturedAt: new Date().toISOString(),
      componentsCount: Object.keys(comps).length,
      rawHtmlBytes: Buffer.byteLength(rawHtml, "utf8"),
      componentsFile: compPath,
      sourceDir,
    };
  }

  await mkdir(sourceDir, { recursive: true });
  let meta;
  await withPage("--url", url, async page => {
    await resize(page, 1440);
    meta = await page.evaluate(discoverComponents, 32);
  });

  const compCount = Object.keys(meta.components).length;
  const htmlBytes = Buffer.byteLength(meta.html, "utf8");
  if (BLOCKED_TITLES.test(meta.title || "") || compCount < 6 || htmlBytes < 1200) {
    await rm(pageDir, { recursive: true, force: true });
    throw new Error(`Skipped (blocked/sparse): title="${meta.title}" comps=${compCount} bytes=${htmlBytes}`);
  }

  await writeFile(join(pageDir, "raw.html"), meta.html, "utf8");
  await writeFile(compPath, JSON.stringify(meta.components, null, 2) + "\n", "utf8");
  await writeFile(join(pageDir, "text-outline.json"), JSON.stringify(meta.textOutline, null, 2) + "\n", "utf8");

  const { stdout } = await run("node", [LAYOUT_SCRIPT, "--url", url, compPath, sourceDir], {
    timeout: 45000,
    maxBuffer: 25 * 1024 * 1024,
  });
  await writeFile(join(sourceDir, "layout.md"), stdout, "utf8");

  return {
    id,
    target: url,
    category,
    title: meta.title,
    capturedAt: new Date().toISOString(),
    componentsCount: compCount,
    rawHtmlBytes: htmlBytes,
    componentsFile: compPath,
    sourceDir,
  };
}

async function captureGroup(candidates, category, targetCount) {
  const results = [];
  let cursor = 0;

  async function worker() {
    while (true) {
      if (results.length >= targetCount) return;
      const idx = cursor++;
      if (idx >= candidates.length) return;
      const [id, url] = candidates[idx];
      try {
        const entry = await captureOne(id, url, category);
        if (results.length < targetCount) {
          results.push(entry);
          console.log(`[OK ${category} ${results.length}/${targetCount}] ${id} (${entry.componentsCount} comps, ${(entry.rawHtmlBytes/1024).toFixed(1)} KB)`);
        }
      } catch (err) {
        console.log(`[SKIP ${category}] ${id}: ${String(err.message || err).slice(0, 120)}`);
      }
    }
  }

  await Promise.all(Array.from({ length: CONCURRENCY }, () => worker()));
  return results;
}

await mkdir(CORPUS_DIR, { recursive: true });
console.log(`=== Capturing ${TARGET_PER_GROUP} SaaS + ${TARGET_PER_GROUP} Fortune 500 = 100 webpages ===`);
const saas = await captureGroup(SAAS_CANDIDATES, "SaaS", TARGET_PER_GROUP);
const f500 = await captureGroup(F500_CANDIDATES, "Fortune 500", TARGET_PER_GROUP);
const manifest = [...saas, ...f500];
await writeFile(join(CORPUS_DIR, "manifest.json"), JSON.stringify(manifest, null, 2) + "\n", "utf8");
console.log(`\nDONE: Captured ${saas.length} SaaS + ${f500.length} Fortune 500 = ${manifest.length} total webpages.`);
