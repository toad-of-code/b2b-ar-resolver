import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { InvoiceTable, Invoice } from "@/components/invoice_table"

async function getInvoices(): Promise<Invoice[]> {
  try {
    const res = await fetch("http://localhost:8000/api/v1/invoices", { cache: 'no-store' });
    if (!res.ok) {
      console.error("Failed to fetch invoices");
      return [];
    }
    return res.json();
  } catch (e) {
    console.error("Error fetching invoices:", e);
    return [];
  }
}

export default async function Dashboard() {
  const invoices = await getInvoices();
  
  const totalRecovered = invoices
    .filter(inv => inv.current_state === "paid")
    .reduce((sum, inv) => sum + Number(inv.amount), 0);
    
  const totalLocked = invoices
    .filter(inv => inv.current_state === "hard_lock" || inv.current_state === "legal_dispute")
    .length;

  return (
    <main className="flex min-h-screen flex-col p-8 md:p-24 dark bg-background text-foreground">
      <div className="z-10 w-full max-w-5xl mx-auto items-center justify-between font-mono text-sm">
        <h1 className="text-4xl font-bold mb-8 tracking-tight bg-gradient-to-r from-blue-400 to-emerald-400 text-transparent bg-clip-text">Enterprise AR Dashboard</h1>
        
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4 mb-8">
          <Card className="bg-card/50 backdrop-blur-sm border-primary/20">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">Total Revenue Recovered</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-emerald-400">
                {new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(totalRecovered)}
              </div>
            </CardContent>
          </Card>
          <Card className="bg-card/50 backdrop-blur-sm border-destructive/20">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">Locked / Disputed</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold text-destructive">
                {totalLocked} Invoices
              </div>
            </CardContent>
          </Card>
        </div>

        <div className="w-full mt-12">
          <h2 className="text-2xl font-semibold mb-4 text-foreground/80">Immutable Audit Trail</h2>
          <InvoiceTable invoices={invoices} />
        </div>
      </div>
    </main>
  )
}
