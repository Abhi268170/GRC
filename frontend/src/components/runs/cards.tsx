"use client";

import { Ban, CheckCircle2, ChevronDown, FileText, Loader2, Paperclip, PartyPopper, Send, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import type { CardSubmit, EvidenceFile, QuestionState, Workspace } from "@/lib/types";

import { RichText } from "./rich-text";

/**
 * A domain's questions as cards to fill in. A card has the question, the help written when the
 * assessment was built, a box for the answer in the person's own words, and documents. One submission
 * settles the question: the AI suggests a rating for every requirement from it, and nothing is asked
 * afterwards.
 */

function NaDialog({ question, onClose, onConfirm, busy }: { question: QuestionState; onClose: () => void; onConfirm: (reason: string) => void; busy: boolean }) {
  const [reason, setReason] = useState(question.proposed_na_reason ?? "");
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Doesn't apply to you?</DialogTitle>
          <DialogDescription>The requirements this question covers will be marked not applicable, with your reason recorded.</DialogDescription>
        </DialogHeader>
        <Textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why doesn't it apply?" />
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button onClick={() => onConfirm(reason)} disabled={reason.trim().length < 3 || busy}>Mark not applicable</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function Attached({ ws, ids, onRemove }: { ws: Workspace; ids: string[]; onRemove: (id: string) => void }) {
  if (ids.length === 0) return null;
  const evidence = new Map(ws.evidence.map((e) => [e.id, e]));
  return (
    <div className="flex flex-wrap gap-1.5">
      {ids.map((id) => {
        const e = evidence.get(id);
        return (
          <span key={id} className="inline-flex items-center gap-1.5 rounded-lg bg-background py-1.5 pl-3 pr-1.5 text-xs">
            {e?.processing_status === "ready" ? <FileText className="size-3.5" /> : e?.processing_status === "failed" ? <X className="size-3.5 text-destructive" /> : <Loader2 className="size-3.5 animate-spin" />}
            <span className="max-w-48 truncate">{e?.filename ?? "Uploading…"}</span>
            {e && e.processing_status !== "ready" && <span className="text-muted-foreground">{e.processing_status === "failed" ? "failed" : "reading…"}</span>}
            <button type="button" onClick={() => onRemove(id)} className="rounded p-0.5 hover:bg-muted" aria-label={`Remove ${e?.filename ?? "file"}`}><X className="size-3" /></button>
          </span>
        );
      })}
    </div>
  );
}

function AttachButton({ onUpload, onAdded, disabled }: { onUpload: (f: File) => Promise<EvidenceFile | undefined>; onAdded: (id: string) => void; disabled: boolean }) {
  const [uploading, setUploading] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button type="button" variant="outline" size="sm" onClick={() => input.current?.click()} disabled={disabled || uploading}>
        {uploading ? <Loader2 className="animate-spin" /> : <Paperclip />} Attach documents
      </Button>
      <input ref={input} type="file" hidden accept=".pdf,.docx,.xlsx,.csv,.txt,.md,.png,.jpg,.jpeg" onChange={async (e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        if (!f) return;
        setUploading(true);
        const ev = await onUpload(f);
        setUploading(false);
        if (ev) onAdded(ev.id);
      }} />
    </>
  );
}

/** True while a file attached to the card is still being read (or failed): the card can't be submitted yet. */
const notReady = (ws: Workspace, ids: string[]) => ids.some((id) => ws.evidence.find((e) => e.id === id)?.processing_status !== "ready");

/** The record of an answered question: what was written. */
function Answered({ q, earlier }: { q: QuestionState; earlier: QuestionState[] }) {
  return (
    <div className="rounded-3xl bg-muted p-5">
      <p className="mb-2 flex items-center gap-1.5 text-xs text-muted-foreground">
        <CheckCircle2 className="size-3.5 text-success" /> {q.status === "skipped_na" ? "Marked not applicable" : "Answered"}
      </p>
      <p className="text-[15px] leading-relaxed">{q.text}</p>
      {q.answer ? <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed">{q.answer}</p>
        : <p className="mt-1.5 text-sm text-muted-foreground">No written answer.</p>}
      {/* Follow-ups answered in the earlier conversation view. Cards don't ask any. */}
      {earlier.filter((f) => f.answer).length > 0 && (
        <div className="mt-4 space-y-3 border-t border-border pt-4">
          {earlier.filter((f) => f.answer).map((f) => (
            <div key={f.id}>
              <p className="text-xs text-muted-foreground">{f.text}</p>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed">{f.answer}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

/** The open question: its help, the answer in the person's own words, documents. */
function QuestionCard({ ws, q, submitting, naBusy, onSubmit, onUpload, onNa }: {
  ws: Workspace; q: QuestionState; submitting: boolean; naBusy: boolean;
  onSubmit: (body: CardSubmit) => Promise<boolean>; onUpload: (f: File) => Promise<EvidenceFile | undefined>; onNa: (q: string, reason: string) => void;
}) {
  const [text, setText] = useState("");
  const [attached, setAttached] = useState<string[]>([]);
  const [about, setAbout] = useState(false);
  const [askNa, setAskNa] = useState(false);
  const help = q.help;
  const working = ws.editable && !ws.ai_paused;
  const canSubmit = working && !submitting && !notReady(ws, attached) && (text.trim() !== "" || attached.length > 0);

  return (
    <div className="@container overflow-hidden rounded-3xl bg-muted animate-in fade-in-0 slide-in-from-bottom-2 duration-300 ease-smooth">
      <div className="glass-brand p-5 text-black">
        <p className="mb-2 text-xs text-black/70">Question</p>
        <p className="text-lg leading-relaxed">{q.text}</p>
        {help?.what ? <p className="mt-2 text-sm leading-relaxed text-black/75">{help.what}</p>
          : !help && q.help_text && <div className="mt-3 text-xs text-black/70"><RichText text={q.help_text} /></div>}
        {q.proposed_na && (
          <div className="mt-3 rounded-2xl bg-white/60 px-3 py-2 text-xs">
            <span className="font-medium">This may not apply to you:</span> {q.proposed_na_reason}
          </div>
        )}
        <div className="mt-4 flex flex-wrap gap-2">
          {(help?.why || help?.how) && (
            <button type="button" onClick={() => setAbout((o) => !o)} aria-expanded={about} className="inline-flex items-center gap-1 rounded-lg bg-white/60 px-3 py-1 text-xs text-black/70 hover:text-black">
              About this question <ChevronDown className={`size-3 transition-transform ${about ? "rotate-180" : ""}`} />
            </button>
          )}
          {ws.editable && (
            <button type="button" onClick={() => setAskNa(true)} disabled={submitting} className="inline-flex items-center gap-1 rounded-lg bg-white/60 px-3 py-1 text-xs text-black/70 hover:text-black">
              <Ban className="size-3" /> Doesn't apply to us
            </button>
          )}
        </div>
        {about && help && (
          <dl className="mt-3 grid gap-x-8 gap-y-3 rounded-2xl bg-white/60 px-4 py-3 text-sm leading-relaxed animate-in fade-in-0 duration-200 ease-smooth @2xl:grid-cols-2">
            {help.why && <div><dt className="text-xs text-black/60">Why it matters</dt><dd className="mt-1">{help.why}</dd></div>}
            {help.how && <div><dt className="text-xs text-black/60">How to answer</dt><dd className="mt-1">{help.how}</dd></div>}
          </dl>
        )}
      </div>

      {working && (
        <div className="space-y-5 p-5">
          <div>
            <label htmlFor={`answer-${q.id}`} className="text-sm font-medium">Your answer</label>
            <p className="mt-0.5 text-xs text-muted-foreground">In your own words. Every requirement in the panel is rated from this one answer and your documents, so the more you cover, the fairer the ratings.</p>
            <Textarea id={`answer-${q.id}`} rows={7} maxLength={8000} value={text} disabled={submitting} onChange={(e) => setText(e.target.value)}
              placeholder="What is in place, which tools you use, who is responsible, how often it happens, and what is written down." className="mt-2 border-border bg-white focus-visible:bg-white dark:bg-background dark:focus-visible:bg-background" />
          </div>

          <div className="space-y-2">
            <p className="text-sm font-medium">Documents <span className="font-normal text-muted-foreground">(optional)</span></p>
            {!!help?.documents.length && (
              <p className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                Useful here:
                {help.documents.map((d) => <span key={d} className="rounded-md bg-background px-2 py-1 text-foreground/80">{d}</span>)}
              </p>
            )}
            <Attached ws={ws} ids={attached} onRemove={(id) => setAttached((a) => a.filter((x) => x !== id))} />
          </div>

          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <AttachButton onUpload={onUpload} disabled={submitting} onAdded={(id) => setAttached((a) => (a.includes(id) ? a : [...a, id]))} />
              <Button type="button" className="ml-auto" disabled={!canSubmit}
                onClick={() => onSubmit({ question_id: q.id, text: text.trim(), evidence_ids: attached })}>
                {submitting ? <Loader2 className="animate-spin" /> : <Send />} {submitting ? "Reading your answer…" : "Submit"}
              </Button>
            </div>
            {submitting && <p className="text-xs text-muted-foreground" role="status">Rating every requirement from your answer. This can take up to a minute.</p>}
          </div>
        </div>
      )}
      {askNa && <NaDialog question={q} busy={naBusy} onClose={() => setAskNa(false)} onConfirm={(reason) => { onNa(q.id, reason); setAskNa(false); }} />}
    </div>
  );
}

export function Cards({ ws, submitting, naBusy, onSubmit, onUpload, onNa }: {
  ws: Workspace; submitting: boolean; naBusy: boolean;
  onSubmit: (body: CardSubmit) => Promise<boolean>; onUpload: (f: File) => Promise<EvidenceFile | undefined>; onNa: (q: string, reason: string) => void;
}) {
  const open = useRef<HTMLDivElement>(null);
  const current = ws.questions.find((q) => q.id === ws.current_question_id && q.kind === "base");
  const openKey = current?.id ?? "done";
  useEffect(() => { open.current?.scrollIntoView({ behavior: "smooth", block: "start" }); }, [openKey]);

  const unrated = ws.requirements.filter((r) => !r.evaluation || r.evaluation.status === "awaiting_ai").length;
  const suggested = ws.requirements.filter((r) => r.evaluation?.status === "ai_suggested").length;
  const closed = ws.domain.status === "completed" ? "This domain is completed."
    : !ws.domain.can_work ? `This domain is assigned to ${ws.domain.assignee?.full_name}.` : "This assessment isn't open for answers.";
  const left = [
    unrated > 0 && `${unrated} ${unrated === 1 ? "requirement still needs" : "requirements still need"} a rating`,
    suggested > 0 && `${suggested} AI ${suggested === 1 ? "suggestion is" : "suggestions are"} waiting to be confirmed`,
  ].filter(Boolean).join(", and ");

  return (
    <div className="h-full space-y-4 overflow-y-auto px-4 py-5 sm:px-6">
      {ws.comments.filter((c) => !c.resolved).map((c) => (
        <div key={c.id} className="rounded-3xl bg-destructive/8 p-5 text-sm">
          <p className="mb-1 text-xs font-medium text-destructive">Reviewer comment from {c.author}</p>{c.comment}
        </div>
      ))}
      {ws.questions.filter((q) => q.kind === "base").map((q) => {
        if (q.id === current?.id) {
          return (
            <div key={q.id} ref={open} className="scroll-mt-5">
              <QuestionCard ws={ws} q={q} submitting={submitting} naBusy={naBusy} onSubmit={onSubmit} onUpload={onUpload} onNa={onNa} />
            </div>
          );
        }
        if (q.status === "pending") return null; // not reached yet; the outline lists it
        return <Answered key={q.id} q={q} earlier={ws.questions.filter((f) => f.kind === "follow_up" && f.parent_id === q.id)} />;
      })}
      {!current && (
        <div ref={open} className="flex items-center gap-3 rounded-3xl bg-primary p-5 text-sm text-primary-foreground">
          <PartyPopper className="size-5 shrink-0 text-brand" />
          <span>
            All questions in this domain are answered.{" "}
            {left ? `${left}: see the panel. Then complete the domain.` : ws.domain.status === "completed" ? "" : "Every rating is confirmed, so you can complete the domain."}
          </span>
        </div>
      )}
      {current && ws.editable && ws.ai_paused && (
        <div className="rounded-xl bg-muted px-5 py-3 text-center text-sm text-muted-foreground">
          AI assistance for this assessment has reached its limit. Rate the requirements in the panel.
        </div>
      )}
      {!ws.editable && <div className="rounded-xl bg-muted px-5 py-3 text-center text-sm text-muted-foreground">{closed}</div>}
    </div>
  );
}
