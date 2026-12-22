"use client";

import { useEffect, useState } from "react";
import LegalRichTextEditor from "./LegalRichTextEditor";
import { apiRequest } from "@/lib/api";

interface Props { title: string; description: string; starterContent: string; publicPath: string; adminPath: string; }

export default function LegalDocumentSettings({ title, description, starterContent, publicPath, adminPath }: Props) {
  const [content, setContent] = useState("");
  const [status, setStatus] = useState<"loading" | "failed" | "empty" | "saved">("loading");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiRequest<{ content: string } | null>(publicPath)
      .then((response) => { setContent(response?.content || ""); setStatus(response?.content ? "saved" : "empty"); })
      .catch((err) => { setMessage(err instanceof Error ? err.message : `Unable to load ${title}.`); setStatus("failed"); });
  }, [publicPath, title]);

  const save = async () => {
    setSaving(true); setMessage("");
    try {
      const response = await apiRequest<{ content: string }>(adminPath, { method: "PATCH", body: JSON.stringify({ content }) });
      setContent(response.content); setStatus("saved"); setMessage(`${title} saved.`);
    } catch (err) { setMessage(err instanceof Error ? err.message : `Unable to save ${title}.`); }
    finally { setSaving(false); }
  };

  const editable = status === "empty" || status === "saved";
  return <section className="rounded-2xl border bg-white">
    <header className="flex items-center justify-between border-b px-6 py-5"><div><h2 className="text-xl font-bold">{title}</h2><p className="text-sm text-slate-500">{description}</p></div><button disabled={saving || !editable || !content.trim()} onClick={() => void save()} className="rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Saving..." : "Save changes"}</button></header>
    <div className="p-6">
      {status === "loading" && <p className="py-10 text-center text-sm text-slate-400">Loading…</p>}
      {status === "empty" && <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900"><span>Nothing is saved yet, so the app shows its built-in text.</span>{!content && <button type="button" onClick={() => setContent(starterContent)} className="font-semibold text-blue-700">Use a starter draft</button>}</div>}
      {editable && <LegalRichTextEditor value={content} onChange={setContent} />}
      <p className="mt-3 min-h-5 text-sm text-blue-600">{message}</p>
    </div>
  </section>;
}
