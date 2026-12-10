"use client"

import * as React from "react"
import { apiFetch } from "@/lib/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Loader2, Play, FlaskConical, CheckCircle2, AlertCircle } from "lucide-react"

interface ScenarioOption {
  id: string
  label: string
  hint: string
}

const SCENARIOS: ScenarioOption[] = [
  { id: "promise_to_pay", label: "Promise to Pay", hint: "Pauses dunning on client promise" },
  { id: "dispute", label: "Dispute", hint: "Escalates angry dispute to legal hold" },
  { id: "partial_payment", label: "Partial Payment", hint: "Creates simulated partial payment link" },
  { id: "missing_po", label: "Missing PO", hint: "Flags missing purchase order & pauses" },
  { id: "ledger_conflict", label: "Ledger Conflict", hint: "Simulated MCP reconciliation check" },
  { id: "neft_payment", label: "NEFT Payment", hint: "Generates simulated Smart Collect VA" },
  { id: "contact_update", label: "Contact Update", hint: "Routes invoice to updated AP email" },
  { id: "payment_failed", label: "Payment Failed", hint: "Processes payment.failed webhook" },
  { id: "mandate_failure", label: "Mandate Failure", hint: "Generates simulated e-mandate link" },
  { id: "virtual_account_credited", label: "VA Credited", hint: "Settles offline NEFT/RTGS transfer" },
  { id: "voice_recovery", label: "Voice Recovery", hint: "TRAI 9–6 IST Hinglish call check" },
  { id: "payment_captured", label: "Payment Captured", hint: "Marks invoice paid with audit trail" },
]

interface JobResult {
  job_id: string
  status: string
  scenario: string
  invoice_id: string
  new_state: string | null
  simulated: boolean
}

export function DemoSimulator({ onComplete }: { onComplete: () => void }) {
  const [amount, setAmount] = React.useState("150000")
  const [runningScenario, setRunningScenario] = React.useState<string | null>(null)
  const [statusText, setStatusText] = React.useState<string | null>(null)
  const [errorText, setErrorText] = React.useState<string | null>(null)
  const [lastJob, setLastJob] = React.useState<JobResult | null>(null)

  const runScenario = async (scenarioId: string) => {
    const parsedAmount = Number(amount)
    if (!Number.isFinite(parsedAmount) || parsedAmount <= 0 || parsedAmount > 100_000_000) {
      setErrorText("Amount must be between ₹1 and ₹10,00,00,000.")
      return
    }

    setRunningScenario(scenarioId)
    setErrorText(null)
    setStatusText(`Enqueueing "${scenarioId}" on RQ worker...`)

    try {
      const res = await apiFetch("/api/v1/demo/simulate-async", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: scenarioId, amount: parsedAmount }),
      })

      if (!res.ok) {
        let detail = `HTTP ${res.status}`
        try {
          const errJson = await res.json()
          if (errJson?.detail) detail = String(errJson.detail)
        } catch {
          // ignore JSON parse error
        }
        throw new Error(detail)
      }

      const enqueued = await res.json()
      const jobId: string = enqueued.job_id
      setStatusText(`Job ${jobId.slice(0, 8)} queued — waiting for RQ worker...`)

      let finalJob: JobResult | null = null
      for (let attempt = 0; attempt < 30; attempt++) {
        await new Promise((r) => setTimeout(r, 350))
        const pollRes = await apiFetch(`/api/v1/demo/jobs/${jobId}`, { cache: "no-store" })
        if (!pollRes.ok) {
          throw new Error(`Job status check failed (HTTP ${pollRes.status})`)
        }
        const pollData: JobResult = await pollRes.json()
        if (["finished", "failed", "stopped", "canceled"].includes(pollData.status)) {
          finalJob = pollData
          break
        }
      }

      if (!finalJob) {
        throw new Error("Worker job timed out while polling.")
      }
      if (finalJob.status !== "finished") {
        throw new Error(`Worker job ended with status: ${finalJob.status}`)
      }

      setLastJob(finalJob)
      setStatusText(null)
      onComplete()
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Failed to run simulation")
      setStatusText(null)
    } finally {
      setRunningScenario(null)
    }
  }

  return (
    <Card className="bg-card/60 backdrop-blur border-border/50">
      <CardHeader className="pb-3 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <FlaskConical className="h-4 w-4 text-blue-400" />
            <CardTitle className="text-sm font-semibold">Interactive Demo Simulator</CardTitle>
            <Badge variant="outline" className="text-[10px] bg-blue-500/10 text-blue-400 border-blue-500/30">
              Simulated Mode • ₹0 Sandbox
            </Badge>
          </div>
          <p className="text-xs text-muted-foreground">
            Triggers real PostgreSQL state transitions and RQ worker jobs with inert simulated Razorpay, WhatsApp, and voice adapters.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="demo-amount" className="text-xs text-muted-foreground whitespace-nowrap">
            Amount (₹)
          </label>
          <input
            id="demo-amount"
            type="number"
            min={1}
            max={100000000}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            disabled={runningScenario !== null}
            className="h-8 w-28 rounded-md border border-border bg-background px-2 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-ring"
          />
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2">
          {SCENARIOS.map((s) => {
            const isRunning = runningScenario === s.id
            return (
              <Button
                key={s.id}
                variant="outline"
                size="sm"
                disabled={runningScenario !== null}
                onClick={() => void runScenario(s.id)}
                title={s.hint}
                className="justify-start text-xs h-auto py-2 px-2.5 flex-col items-start gap-0.5"
              >
                <span className="flex items-center gap-1.5 font-medium">
                  {isRunning ? (
                    <Loader2 className="h-3 w-3 animate-spin text-blue-400" />
                  ) : (
                    <Play className="h-3 w-3 text-emerald-400" />
                  )}
                  {s.label}
                </span>
                <span className="text-[10px] text-muted-foreground font-normal truncate max-w-full">
                  {s.hint}
                </span>
              </Button>
            )
          })}
        </div>

        {statusText && (
          <div className="flex items-center gap-2 text-xs text-blue-400 bg-blue-500/10 border border-blue-500/20 rounded-md px-3 py-2">
            <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />
            <span>{statusText}</span>
          </div>
        )}

        {errorText && (
          <div className="flex items-center gap-2 text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-md px-3 py-2">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{errorText}</span>
          </div>
        )}

        {lastJob && !errorText && !statusText && (
          <div className="flex items-center justify-between flex-wrap gap-2 text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 rounded-md px-3 py-2">
            <span className="flex items-center gap-2">
              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
              <span>
                Completed <strong>{lastJob.scenario}</strong> → Invoice{" "}
                <code className="font-mono">{lastJob.invoice_id}</code> (state:{" "}
                <strong>{lastJob.new_state ?? "unknown"}</strong>)
              </span>
            </span>
            <span className="text-[10px] text-muted-foreground font-mono">
              RQ Job {lastJob.job_id.slice(0, 8)} {lastJob.simulated ? "• Simulated External APIs" : ""}
            </span>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
