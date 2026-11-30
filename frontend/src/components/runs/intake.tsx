"use client";

import { ArrowRight, FileText, Loader2, Paperclip, Upload, X } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api, errorMessage } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import type { EvidenceFile, RunDetail } from "@/lib/types";
import { useQueryClient } from "@tanstack/react-query";

export function Working({ title, text }: { title: string; text: string }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-3xl bg-card px-6 py-20 text-center">
      <p className="font-medium">{title}</p>
      <p className="max-w-md text-sm text-muted-foreground">{text}</p>
      <Loader2 className="mt-2 size-5 animate-spin text-muted-foreground" />
    </div>
  );
}

const MAX_DOCUMENTS = 5;
const ACCEPT = ".pdf,.docx,.xlsx,.csv,.txt,.md,.png,.jpg,.jpeg";

/** Statuses of the intake while the background job works (see services/intake.py). */
export const INTAKE_WORKING = ["generating", "tailoring", "prefilling"];

function size(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function DocumentRow({ doc, onRemove, busy }: { doc: EvidenceFile; onRemove: () => void; busy: boolean }) {
  const status = doc.processing_status;
  return (
    <li className="flex items-center gap-3 rounded-xl bg-muted px-3 py-2.5 text-sm">
      {status === "ready" ? <FileText className="size-4 shrink-0" />
        : status === "failed" ? <X className="size-4 shrink-0 text-destructive" />
          : <Loader2 className="size-4 shrink-0 animate-spin" />}
      <span className="min-w-0 flex-1 truncate">{doc.filename}</span>
      <span className={`shrink-0 text-xs ${status === "failed" ? "text-destructive" : "text-muted-foreground"}`}>
        {status === "ready" ? size(doc.size_bytes) : status === "failed" ? "Couldn't be read" : "Reading…"}
      </span>
      <button type="button" onClick={onRemove} disabled={busy} aria-label={`Remove ${doc.filename}`}
        className="rounded p-0.5 text-muted-foreground hover:bg-background hover:text-foreground disabled:opacity-50"><X className="size-4" /></button>
    </li>
  );
}

/** The first step of a run: upload up to five records the AI reads to rate requirements before the
 *  domains open, or continue without any. Either way the questions are tailored to the company. */
function DocumentsCard({ run }: { run: RunDetail }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const refresh = () => qc.invalidateQueries({ queryKey: ["run", run.id] });
  const docs = run.documents;
  const ready = docs.filter((d) => d.processing_status === "ready");
  const reading = docs.some((d) => d.processing_status === "pending" || d.processing_status === "processing");
  const failed = docs.some((d) => d.processing_status === "failed");
  const room = MAX_DOCUMENTS - docs.length - uploading;

  const start = useAction((ids: string[]) => api(`/runs/${run.id}/intake/documents`, { body: { evidence_ids: ids } }),
    { invalidate: [["run", run.id], ["runs"]] });
  const remove = useAction((id: string) => api(`/runs/${run.id}/intake/documents/${id}`, { method: "DELETE" }),
    { invalidate: [["run", run.id]] });

  async function add(files: File[]) {
    if (files.length > room) toast.error(`Up to ${MAX_DOCUMENTS} documents can be added before the start. You can attach more in the domains.`);
    const batch = files.slice(0, Math.max(0, room));
    setUploading((n) => n + batch.length);
    await Promise.all(batch.map(async (file) => {
      const form = new FormData();
      form.append("file", file);
      try {
        await api(`/runs/${run.id}/evidence`, { form });
      } catch (e) {
        toast.error(`${file.name}: ${errorMessage(e)}`);
      } finally {
        setUploading((n) => n - 1);
      }
    }));
    await refresh();
  }

  const busy = start.isPending || remove.isPending;
  if (!run.can_review) {
    return (
      <div className="rounded-3xl bg-card p-6 sm:p-8">
        <h3 className="text-xl tracking-tight">This assessment hasn&apos;t started yet</h3>
        <p className="mt-2 text-sm text-muted-foreground">{run.started_by.full_name} is adding the documents it starts from. You can work on it once they have.</p>
      </div>
    );
  }
  return (
    <div className="rounded-3xl bg-card p-6 shadow-[0_24px_60px_-20px_rgb(0_0_0/0.35)] sm:p-8">
      <p className="text-sm text-muted-foreground">Before you start</p>
      <h3 className="mt-2 text-2xl leading-snug tracking-tight">Add the records you already have</h3>
      <p className="mt-2 text-sm text-muted-foreground">
        Upload up to {MAX_DOCUMENTS} documents. The AI reads them and suggests a rating for every requirement they cover,
        so the domains open already filled in. You check and confirm each rating later.
      </p>

      {run.records.length > 0 && (
        <div className="mt-5">
          <p className="text-sm font-medium">Most useful for this assessment</p>
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {run.records.map((r) => <li key={r} className="rounded-md bg-muted px-2.5 py-1 text-xs text-foreground/80">{r}</li>)}
          </ul>
        </div>
      )}

      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); if (room > 0 && !busy) add(Array.from(e.dataTransfer.files)); }}
        className={`mt-5 flex flex-col items-center gap-2 rounded-2xl border-2 border-dashed px-4 py-6 text-center transition-colors ${dragOver ? "border-brand bg-brand/5" : "border-border"}`}
      >
        <Upload className="size-5 text-muted-foreground" />
        <p className="text-sm text-muted-foreground">
          {room > 0 ? <>Drop files here, or</> : <>That&apos;s the maximum before the start. You can attach more in the domains.</>}
        </p>
        {room > 0 && (
          <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()} disabled={busy}>
            {uploading > 0 ? <Loader2 className="animate-spin" /> : <Paperclip />} Choose files
          </Button>
        )}
        <p className="text-xs text-muted-foreground">PDF, Word, Excel, CSV, text, PNG or JPG, up to 25 MB each · {docs.length} of {MAX_DOCUMENTS} added</p>
        <input ref={input} type="file" hidden multiple accept={ACCEPT} onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) add(files);
        }} />
      </div>

      {(docs.length > 0 || uploading > 0) && (
        <ul className="mt-4 space-y-1.5">
          {docs.map((d) => <DocumentRow key={d.id} doc={d} busy={busy} onRemove={() => remove.mutate(d.id)} />)}
          {Array.from({ length: uploading }).map((_, i) => (
            <li key={`up-${i}`} className="flex items-center gap-3 rounded-xl bg-muted px-3 py-2.5 text-sm text-muted-foreground"><Loader2 className="size-4 animate-spin" /> Uploading…</li>
          ))}
        </ul>
      )}
      {failed && <p className="mt-2 text-xs text-destructive">Remove the files that couldn&apos;t be read, or upload them again, before you continue.</p>}

      <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-between">
        <Button variant="ghost" onClick={() => start.mutate([])} disabled={busy || uploading > 0}>Continue without documents</Button>
        <Button onClick={() => start.mutate(ready.map((d) => d.id))} disabled={busy || uploading > 0 || reading || failed || ready.length === 0}>
          {start.isPending ? <Loader2 className="animate-spin" /> : null}
          {reading ? "Reading your documents…" : "Rate my documents and start"} {!reading && <ArrowRight />}
        </Button>
      </div>
    </div>
  );
}

export function IntakeView({ run }: { run: RunDetail }) {
  const status = run.intake?.status ?? "documents";
  const working = INTAKE_WORKING.includes(status);
  const withDocuments = (run.intake?.document_ids?.length ?? 0) > 0;
  return (
    <Dialog open>
      <DialogContent
        showCloseButton={false}
        overlayClassName="bg-black/45 supports-backdrop-filter:backdrop-blur-sm"
        onEscapeKeyDown={(e) => e.preventDefault()}
        onInteractOutside={(e) => e.preventDefault()}
        className="max-h-[calc(100dvh-2rem)] max-w-[calc(100%-2rem)] gap-4 overflow-y-auto bg-transparent p-0 shadow-none ring-0 sm:max-w-xl"
      >
        <DialogTitle className="sr-only">Add your documents before you start</DialogTitle>
        <DialogDescription className="sr-only">The AI reads them and suggests ratings before the domains open. You can continue without documents.</DialogDescription>
        {working ? (
          status === "prefilling" ? (
            <Working title="Reading your documents"
              text="Suggesting a rating for every requirement your documents cover, so the domains open filled in. This takes a minute or two." />
          ) : status === "tailoring" ? (
            <Working title="Tailoring your assessment"
              text={withDocuments
                ? "Fitting the questions to your company and your documents, then rating the requirements they cover. This takes a few minutes."
                : "Rewording questions for your company and flagging any that probably don't apply. Usually under a minute."} />
          ) : (
            <Working title="Preparing your assessment" text="Getting the assessment ready for your company." />
          )
        ) : (
          <DocumentsCard run={run} />
        )}
      </DialogContent>
    </Dialog>
  );
}
