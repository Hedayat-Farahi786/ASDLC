"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { Card, CardHeader, CardTitle, Button, Input, Dialog } from "./ui";

export function RollbackPanel({ workItemId, ticketKey }: { workItemId: string; ticketKey?: string }) {
  const [open, setOpen] = useState<null | "pr" | "ticket">(null);
  const [reason, setReason] = useState("");
  const [result, setResult] = useState<any>(null);

  async function run() {
    const body = { work_item_id: workItemId, reason, actor: "user" };
    const res = open === "pr" ? await api.rollbackPr(body) : await api.rollbackTicket(body);
    setResult(res);
    setOpen(null);
    setReason("");
  }

  return (
    <Card>
      <CardHeader><CardTitle>Rollback</CardTitle></CardHeader>
      <div className="flex gap-2">
        <Button variant="outline" onClick={() => setOpen("pr")}>Rollback PR</Button>
        <Button variant="danger" onClick={() => setOpen("ticket")}>Rollback Ticket</Button>
      </div>
      {result && <pre className="mt-3 max-h-40 overflow-auto rounded bg-input p-2 text-xs">{JSON.stringify(result.actions || result, null, 2)}</pre>}

      <Dialog
        open={!!open}
        onClose={() => setOpen(null)}
        title={open === "pr" ? "Rollback PR" : "Rollback Ticket"}
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(null)}>Cancel</Button>
            <Button variant="danger" disabled={!reason.trim()} onClick={run}>Confirm Rollback</Button>
          </>
        }
      >
        <p className="mb-2 text-sm text-muted">
          {open === "pr"
            ? "Closes the PR, deletes the branch and reopens the Jira ticket."
            : "Cancels the Jira ticket and reverses all artifacts. This is hard to undo."}
        </p>
        <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" />
      </Dialog>
    </Card>
  );
}
