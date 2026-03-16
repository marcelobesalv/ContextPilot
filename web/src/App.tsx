import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Dashboard from "@/pages/Dashboard";
import Settings from "@/pages/Settings";
import { Toaster } from "@/components/ui/toaster";
import { NavLink } from "react-router-dom";
import { LayoutDashboard, Settings2, Compass } from "lucide-react";
import { cn } from "@/lib/utils";

/** Top-level navigation sidebar link. */
function NavItem({
  to,
  icon: Icon,
  label,
}: {
  to: string;
  icon: React.ElementType;
  label: string;
}) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        cn(
          "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
          isActive
            ? "bg-primary text-primary-foreground"
            : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
        )
      }
    >
      <Icon className="h-4 w-4" />
      {label}
    </NavLink>
  );
}

/** Root application component — sets up routing and global layout. */
export default function App() {
  return (
    <BrowserRouter>
      <div className="flex h-screen overflow-hidden bg-background">
        {/* Sidebar */}
        <aside className="w-56 flex-shrink-0 border-r bg-card p-4 flex flex-col gap-1">
          <div className="flex items-center gap-2 mb-6 px-1">
            <Compass className="h-5 w-5 text-primary" />
            <span className="font-semibold text-base tracking-tight">ContextPilot</span>
          </div>
          <nav className="flex flex-col gap-1">
            <NavItem to="/dashboard" icon={LayoutDashboard} label="Dashboard" />
            <NavItem to="/settings" icon={Settings2} label="Settings" />
          </nav>
          <div className="mt-auto">
            <p className="text-xs text-muted-foreground px-1">
              Powered by Claude AI
            </p>
          </div>
        </aside>

        {/* Main content */}
        <main className="flex-1 overflow-auto">
          <Routes>
            <Route path="/" element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>
      </div>
      <Toaster />
    </BrowserRouter>
  );
}
