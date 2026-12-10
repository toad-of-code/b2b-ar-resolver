"use client"

import * as React from "react"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Badge } from "@/components/ui/badge"
import { ChevronDown, ChevronRight } from "lucide-react"

import { apiFetch } from "@/lib/api"

export interface Invoice {
  id: string
  amount: number
  current_state: string
  customer_id: string
  customer_phone?: string
  created_at?: string
  updated_at?: string
  due_date?: string
  promise_date?: string
}

interface AuditLog {
  action: string
  from_state?: string
  to_state?: string
  metadata?: Record<string, unknown>
  metadata_payload?: Record<string, unknown>
  timestamp?: string
  created_at?: string
}

interface InvoiceTableProps {
  invoices: Invoice[]
}

const STATE_COLORS: Record<string, { bg: string; text: string; border: string }> = {
  new: { bg: "bg-zinc-500/10", text: "text-zinc-400", border: "border-zinc-500/30" },
  net_30_warning: { bg: "bg-amber-500/10", text: "text-amber-400", border: "border-amber-500/30" },
  net_45_escalation: { bg: "bg-orange-500/10", text: "text-orange-400", border: "border-orange-500/30" },
  promise_to_pay_hold: { bg: "bg-blue-500/10", text: "text-blue-400", border: "border-blue-500/30" },
  paid: { bg: "bg-emerald-500/10", text: "text-emerald-400", border: "border-emerald-500/30" },
  hard_lock: { bg: "bg-red-500/10", text: "text-red-400", border: "border-red-500/30" },
  legal_dispute: { bg: "bg-red-500/10", text: "text-red-400", border: "border-red-500/30" },
  dispute_raised: { bg: "bg-rose-500/10", text: "text-rose-400", border: "border-rose-500/30" },
}

const DEFAULT_COLOR = { bg: "bg-muted/50", text: "text-muted-foreground", border: "border-border" }

function formatState(state: string) {
  return state
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
}

function isOverdue(dueDate?: string): boolean {
  if (!dueDate) return false
  return new Date(dueDate) < new Date()
}

function AuditTrail({ invoiceId }: { invoiceId: string }) {
  const [logs, setLogs] = React.useState<AuditLog[]>([])
  const [loading, setLoading] = React.useState(true)
  const [error, setError] = React.useState<string | null>(null)

  React.useEffect(() => {
    apiFetch(`/api/v1/invoices/${invoiceId}/audit`, { cache: "no-store" })
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json()
      })
      .then((data) => {
        setLogs(data)
        setError(null)
      })
      .catch((err) => {
        setLogs([])
        setError(err instanceof Error ? err.message : "Failed to load audit trail")
      })
      .finally(() => setLoading(false))
  }, [invoiceId])

  if (loading) {
    return (
      <div className="py-3 px-4 text-xs text-muted-foreground">Loading audit trail...</div>
    )
  }

  if (error) {
    return (
      <div className="py-3 px-4 text-xs text-red-400">Error loading audit trail: {error}</div>
    )
  }

  if (logs.length === 0) {
    return (
      <div className="py-3 px-4 text-xs text-muted-foreground">No audit entries yet.</div>
    )
  }

  return (
    <div className="py-3 px-4 space-y-2">
      <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-2">
        Audit Trail — {logs.length} entries
      </div>
      <div className="relative border-l border-border/50 ml-2 space-y-3">
        {logs.map((log, idx) => {
          const fromColor = STATE_COLORS[log.from_state || ""] || DEFAULT_COLOR
          const toColor = STATE_COLORS[log.to_state || ""] || DEFAULT_COLOR

          return (
            <div key={idx} className="relative pl-5">
              <span className="absolute -left-[5px] top-1.5 h-2.5 w-2.5 rounded-full bg-border border-2 border-background" />
              <div className="flex items-start gap-2 flex-wrap">
                <span className="text-xs font-medium text-foreground/80">
                  {log.action.replace(/_/g, " ")}
                </span>
                {log.from_state && log.to_state && log.from_state !== log.to_state && (
                  <span className="text-[10px] text-muted-foreground flex items-center gap-1">
                    <span className={`px-1.5 py-0.5 rounded ${fromColor.bg} ${fromColor.text}`}>
                      {formatState(log.from_state)}
                    </span>
                    →
                    <span className={`px-1.5 py-0.5 rounded ${toColor.bg} ${toColor.text}`}>
                      {formatState(log.to_state)}
                    </span>
                  </span>
                )}
              </div>
              {(log.timestamp || log.created_at) && (
                <div className="text-[10px] text-muted-foreground mt-0.5">
                  {new Date((log.timestamp || log.created_at)!).toLocaleString("en-IN")}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function InvoiceTable({ invoices }: InvoiceTableProps) {
  const [expandedId, setExpandedId] = React.useState<string | null>(null)

  const toggle = (id: string) => {
    setExpandedId((prev) => (prev === id ? null : id))
  }

  return (
    <div className="rounded-lg border border-border/50 bg-card/40 backdrop-blur overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow className="hover:bg-transparent border-border/50">
            <TableHead className="w-8"></TableHead>
            <TableHead className="text-xs">Invoice ID</TableHead>
            <TableHead className="text-xs">Customer</TableHead>
            <TableHead className="text-xs text-right">Amount (₹)</TableHead>
            <TableHead className="text-xs">Status</TableHead>
            <TableHead className="text-xs">Due Date</TableHead>
            <TableHead className="text-xs">Promise Date</TableHead>
            <TableHead className="text-xs text-right">Created</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {invoices.length === 0 ? (
            <TableRow>
              <TableCell colSpan={8} className="h-24 text-center text-muted-foreground text-sm">
                No invoices found. Run a demo scenario to create one.
              </TableCell>
            </TableRow>
          ) : (
            invoices.map((invoice) => {
              const colors = STATE_COLORS[invoice.current_state] || DEFAULT_COLOR
              const overdue = isOverdue(invoice.due_date) && invoice.current_state !== "paid"
              const expanded = expandedId === invoice.id

              return (
                <React.Fragment key={invoice.id}>
                  <TableRow
                    className="cursor-pointer hover:bg-muted/30 transition-colors border-border/30"
                    onClick={() => toggle(invoice.id)}
                  >
                    <TableCell className="w-8 px-3">
                      {expanded ? (
                        <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
                      ) : (
                        <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
                      )}
                    </TableCell>
                    <TableCell className="font-mono text-xs">{invoice.id}</TableCell>
                    <TableCell className="text-xs">{invoice.customer_id}</TableCell>
                    <TableCell className="text-xs text-right font-medium">
                      {new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(invoice.amount)}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant="outline"
                        className={`text-[10px] font-medium px-2 py-0.5 ${colors.bg} ${colors.text} ${colors.border}`}
                      >
                        {formatState(invoice.current_state)}
                      </Badge>
                    </TableCell>
                    <TableCell className={`text-xs ${overdue ? "text-red-400 font-medium" : ""}`}>
                      {invoice.due_date
                        ? new Date(invoice.due_date).toLocaleDateString("en-IN")
                        : "—"}
                      {overdue && " ⚠"}
                    </TableCell>
                    <TableCell className="text-xs">
                      {invoice.promise_date || "—"}
                    </TableCell>
                    <TableCell className="text-xs text-right text-muted-foreground">
                      {invoice.created_at
                        ? new Date(invoice.created_at).toLocaleDateString("en-IN")
                        : "—"}
                    </TableCell>
                  </TableRow>
                  {expanded && (
                    <TableRow className="bg-muted/10 border-border/20">
                      <TableCell colSpan={8} className="p-0">
                        <AuditTrail invoiceId={invoice.id} />
                      </TableCell>
                    </TableRow>
                  )}
                </React.Fragment>
              )
            })
          )}
        </TableBody>
      </Table>
    </div>
  )
}
