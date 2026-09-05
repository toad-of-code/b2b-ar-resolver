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

export interface Invoice {
  id: string;
  amount: number;
  current_state: string;
  customer_id: string;
  customer_phone?: string;
  created_at?: string;
  updated_at?: string;
  due_date?: string;
}

interface InvoiceTableProps {
  invoices: Invoice[];
}

export function InvoiceTable({ invoices }: InvoiceTableProps) {
  const getBadgeVariant = (state: string) => {
    switch (state.toLowerCase()) {
      case "paid":
        return "default";
      case "hard_lock":
      case "legal_dispute":
        return "destructive";
      case "net_30_warning":
      case "net_45_escalation":
        return "outline";
      case "promise_to_pay_hold":
        return "secondary";
      default:
        return "outline";
    }
  }

  return (
    <div className="rounded-md border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Invoice ID</TableHead>
            <TableHead>Customer ID</TableHead>
            <TableHead>Amount (₹)</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="text-right">Created At</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {invoices.length === 0 ? (
            <TableRow>
              <TableCell colSpan={5} className="h-24 text-center">
                No invoices found.
              </TableCell>
            </TableRow>
          ) : (
            invoices.map((invoice) => (
              <TableRow key={invoice.id}>
                <TableCell className="font-medium">{invoice.id}</TableCell>
                <TableCell>{invoice.customer_id}</TableCell>
                <TableCell>{new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(invoice.amount)}</TableCell>
                <TableCell>
                  <Badge variant={getBadgeVariant(invoice.current_state)}>
                    {invoice.current_state.replace(/_/g, " ").toUpperCase()}
                  </Badge>
                </TableCell>
                <TableCell className="text-right">
                  {invoice.created_at ? new Date(invoice.created_at).toISOString().split("T")[0] : "N/A"}
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  )
}
