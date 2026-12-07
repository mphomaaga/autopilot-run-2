import { useRef, useState } from "react";
import type { ResetLink } from "../../api/types";
import { formatDateTime } from "../../lib/time";
import styles from "./ResetLinkBox.module.css";

type CopyState = "idle" | "copied" | "manual";

/** The link the student opens. Built from the address the admin is using (see architecture.md). */
export function resetUrl(token: string): string {
  return `${window.location.origin}/reset-password/${token}`;
}

/**
 * Shows a new reset link in full, once (rules 5.25, 5.32). The link lives only in the parent's
 * state, so leaving or reloading the page loses it. The copy button works on plain http://
 * too, where `navigator.clipboard` doesn't exist.
 */
export default function ResetLinkBox({ link }: { link: ResetLink }) {
  const url = resetUrl(link.token);
  const input = useRef<HTMLInputElement>(null);
  const [copy, setCopy] = useState<CopyState>("idle");

  function selectText() {
    const el = input.current;
    if (!el) return;
    el.focus();
    el.select();
    el.setSelectionRange(0, url.length);
  }

  async function onCopy() {
    if (window.isSecureContext && navigator.clipboard) {
      try {
        await navigator.clipboard.writeText(url);
        setCopy("copied");
        return;
      } catch {
        // fall through to the older way
      }
    }
    selectText();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch {
      ok = false;
    }
    setCopy(ok ? "copied" : "manual");
  }

  return (
    <section className={styles.box} aria-label={`Reset link for ${link.student_number}`}>
      <h2 className={styles.title}>Reset link for {link.student_number}</h2>
      <p className={styles.warning}>
        This link is shown only once. Copy it now and send it to the student yourself: the app
        doesn't send it.
      </p>
      <label className={styles.label} htmlFor={`link-${link.token}`}>
        Link
      </label>
      <input
        id={`link-${link.token}`}
        ref={input}
        className={styles.input}
        type="text"
        readOnly
        value={url}
        onFocus={(e) => e.currentTarget.select()}
      />
      <div className={styles.row}>
        <button type="button" onClick={() => void onCopy()}>
          {copy === "copied" ? "Copied" : "Copy link"}
        </button>
        <span className={styles.expires}>
          Student {link.student_number}. Expires {formatDateTime(link.expires_at)}.
        </span>
      </div>
      {copy === "copied" && (
        <p className={styles.status} role="status">
          Link copied.
        </p>
      )}
      {copy === "manual" && (
        <p className={styles.manual} role="status">
          Copying didn't work. The link is selected: copy it by hand (Ctrl+C, or touch and hold).
        </p>
      )}
    </section>
  );
}
