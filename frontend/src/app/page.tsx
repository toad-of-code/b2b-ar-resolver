"use client"

import { useEffect, useState, useCallback } from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { InvoiceTable, Invoice } from "@/components/invoice_table"
import { DemoSimulator } from "@/components/demo_simulator"
import { Badge } from "@/components/ui/badge"
import {
  IndianRupee,
  ShieldCheck,
  AlertTriangle,
  Clock,
  Handshake,
  Phone,
  AlertCircle,
} from "lucide-react"

import { apiFetch } from "@/lib/api"

export default function Dashboard() {
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [loading, setLoading] = useState(true)
  const [fetchError, setFetchError] = useState<string | null>(null)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const fetchInvoices = useCallback(async () => {
    try {
      const res = await apiFetch("/api/v1/invoices/?limit=200", { cache: "no-store" })
      if (!res.ok) {
        throw new Error(`API returned HTTP ${res.status}`)
      }
      const data = await res.json()
      setInvoices(data)
      setFetchError(null)
      setLastUpdated(new Date())
    } catch (e) {
      console.error("Error fetching invoices:", e)
      setFetchError(e instanceof Error ? e.message : "Failed to reach backend API")
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const initialTimer = setTimeout(() => {
      void fetchInvoices()
    }, 0)
    const interval = setInterval(() => {
      void fetchInvoices()
    }, 5000)
    return () => {
      clearTimeout(initialTimer)
      clearInterval(interval)
    }
  }, [fetchInvoices])

  // Stats
  const totalOutstanding = invoices
    .filter((i) => i.current_state !== "paid")
    .reduce((sum, i) => sum + Number(i.amount), 0)

  const totalRecovered = invoices
    .filter((i) => i.current_state === "paid")
    .reduce((sum, i) => sum + Number(i.amount), 0)

  const activePromises = invoices.filter(
    (i) => i.current_state === "promise_to_pay_hold"
  ).length

  const disputes = invoices.filter(
    (i) => i.current_state === "legal_dispute" || i.current_state === "hard_lock"
  ).length

  const escalated = invoices.filter(
    (i) => i.current_state === "net_45_escalation"
  ).length

  const warned = invoices.filter(
    (i) => i.current_state === "net_30_warning"
  ).length

  const newCount = invoices.filter((i) => i.current_state === "new").length
  const paidCount = invoices.filter((i) => i.current_state === "paid").length

  // State distribution
  const stateGroups = [
    { label: "New", count: newCount, color: "bg-zinc-500" },
    { label: "Net-30", count: warned, color: "bg-amber-500" },
    { label: "Net-45", count: escalated, color: "bg-orange-500" },
    { label: "Promise", count: activePromises, color: "bg-blue-500" },
    { label: "Dispute", count: disputes, color: "bg-red-500" },
    { label: "Paid", count: paidCount, color: "bg-emerald-500" },
  ]
  const totalForBar = invoices.length || 1

  const fmt = (n: number) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n)

  return (
    <main className="flex min-h-screen flex-col">
      {/* Header */}
      <header className="border-b border-border/40 px-8 py-5 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="h-8 w-8 rounded-lg bg-gradient-to-br from-blue-500 to-emerald-500 flex items-center justify-center">
            <IndianRupee className="h-4 w-4 text-white" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight">AR Collections Agent</h1>
            <p className="text-xs text-muted-foreground">Razorpay B2B • Enterprise Dashboard</p>
          </div>
        </div>
        <div className="flex items-center gap-3 flex-wrap">
          <Badge variant="outline" className="text-[10px] bg-amber-500/10 text-amber-400 border-amber-500/30">
            Public Demo • Session Isolated
          </Badge>
          {lastUpdated && (
            <span className="text-xs text-muted-foreground">
              Updated {lastUpdated.toLocaleTimeString("en-IN")}
            </span>
          )}
          <div className="flex items-center gap-1.5">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500"></span>
            </span>
            <span className="text-xs text-emerald-400 font-medium">Live</span>
          </div>
        </div>
      </header>

      <div className="flex-1 p-6 md:p-8 max-w-7xl mx-auto w-full space-y-8">
        {fetchError && (
          <div className="flex items-center gap-2 text-xs text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg px-4 py-2.5">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>Backend connection issue: {fetchError}</span>
          </div>
        )}

        <DemoSimulator onComplete={() => void fetchInvoices()} />
        {/* Stat Cards */}
        <div className="grid gap-4 grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-emerald-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">Revenue Recovered</CardTitle>
              <IndianRupee className="h-3.5 w-3.5 text-emerald-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-emerald-400">{fmt(totalRecovered)}</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">{paidCount} invoices paid</p>
            </CardContent>
          </Card>

          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-amber-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">Outstanding</CardTitle>
              <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-amber-400">{fmt(totalOutstanding)}</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">{invoices.length - paidCount} invoices pending</p>
            </CardContent>
          </Card>

          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-blue-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">Active Promises</CardTitle>
              <Handshake className="h-3.5 w-3.5 text-blue-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-blue-400">{activePromises}</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">Dunning paused</p>
            </CardContent>
          </Card>

          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-red-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">Disputes</CardTitle>
              <ShieldCheck className="h-3.5 w-3.5 text-red-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-red-400">{disputes}</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">Legal / Hard Lock</p>
            </CardContent>
          </Card>

          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-orange-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">Net-45 Escalated</CardTitle>
              <Clock className="h-3.5 w-3.5 text-orange-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-orange-400">{escalated}</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">MSMED KFS sent</p>
            </CardContent>
          </Card>

          <Card className="bg-card/60 backdrop-blur border-border/50 hover:border-violet-500/30 transition-colors">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-1.5">
              <CardTitle className="text-xs font-medium text-muted-foreground">TRAI Compliant</CardTitle>
              <Phone className="h-3.5 w-3.5 text-violet-500" />
            </CardHeader>
            <CardContent>
              <div className="text-xl font-bold text-violet-400">9–6 PM</div>
              <p className="text-[10px] text-muted-foreground mt-0.5">IST contact window</p>
            </CardContent>
          </Card>
        </div>

        {/* State Distribution Bar */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-foreground/70">State Distribution</h2>
            <span className="text-xs text-muted-foreground">{invoices.length} total invoices</span>
          </div>
          <div className="h-3 w-full rounded-full bg-muted/50 overflow-hidden flex">
            {stateGroups.map((g) =>
              g.count > 0 ? (
                <div
                  key={g.label}
                  className={`${g.color} h-full transition-all duration-700 ease-out`}
                  style={{ width: `${(g.count / totalForBar) * 100}%` }}
                  title={`${g.label}: ${g.count}`}
                />
              ) : null
            )}
          </div>
          <div className="flex flex-wrap gap-4 mt-1">
            {stateGroups.map((g) => (
              <div key={g.label} className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className={`inline-block h-2 w-2 rounded-full ${g.color}`} />
                {g.label} ({g.count})
              </div>
            ))}
          </div>
        </div>

        {/* Invoice Table */}
        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-foreground/70">Immutable Audit Trail</h2>
          {loading ? (
            <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
              Loading invoices...
            </div>
          ) : (
            <InvoiceTable invoices={invoices} />
          )}
        </div>
      </div>
    </main>
  )
}
