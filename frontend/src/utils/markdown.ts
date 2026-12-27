import DOMPurify from "dompurify";
import { marked } from "marked";

/**
 * Render assistant-authored Markdown safely.
 *
 * Citation IDs such as `[S2-1]` become accessible inline buttons that open the
 * matching evidence card. Raw HTML from the model is sanitised; links are only
 * kept for http(s) and open outside the app with noopener.
 */
export function renderMarkdown(source: string): string {
  if (!source) return "";
  const prepared = source.replace(
    /[\[【]\s*(S\d+-\d+)\s*[\]】]/g,
    (_match, ref: string) =>
      `<button type="button" class="evidence-citation" data-evidence="${ref}" aria-label="查看证据 ${ref}">${ref}</button>`,
  );
  const parsed = marked.parse(prepared, { async: false, gfm: true, breaks: false });
  const rawHtml = typeof parsed === "string" ? parsed : "";
  const sanitised = DOMPurify.sanitize(rawHtml, {
    ADD_ATTR: ["target", "rel", "data-evidence", "type"],
    FORBID_TAGS: ["style", "form", "input", "iframe", "object"],
  });

  const doc = new DOMParser().parseFromString(sanitised, "text/html");
  doc.querySelectorAll("a").forEach((link) => {
    const href = link.getAttribute("href") || "";
    if (/^https?:\/\//i.test(href)) {
      link.setAttribute("target", "_blank");
      link.setAttribute("rel", "noopener noreferrer");
    } else if (!href.startsWith("#")) {
      link.removeAttribute("href");
    }
  });
  doc.querySelectorAll("button.evidence-citation").forEach((button) => {
    const ref = button.getAttribute("data-evidence") || "";
    if (!/^S\d+-\d+$/.test(ref)) button.remove();
    button.setAttribute("title", `定位证据 ${ref}`);
  });
  return doc.body.innerHTML;
}

