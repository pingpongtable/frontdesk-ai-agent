import { useQuery } from "@tanstack/react-query";
import { cn } from "@workspace/ui";
import { NavLink, Outlet } from "react-router";
import { api } from "../api";
import { useAuth } from "../auth";
import { NAV } from "../nav";
import { initials } from "../format";

export function Layout() {
  const { me, logout, can } = useAuth();
  const queue = useQuery({
    queryKey: ["inbox-counts"],
    queryFn: () => api.get<{ counts: Record<string, number> }>("/api/conversations", { view: "needs_person", limit: 1 }),
    refetchInterval: 15000,
  });
  const waiting = queue.data?.counts.needs_person ?? 0;
  return (
    <div className="flex min-h-screen bg-surface">
      <nav aria-label="Main" className="flex w-[248px] flex-none flex-col gap-1 bg-sidebar px-3.5 py-5">
        <div className="flex items-center gap-2.5 px-2.5 pb-5">
          <span aria-hidden="true" className="flex size-8 items-center justify-center rounded-[9px] bg-avatar font-display text-sm font-bold text-avatar-foreground">
            P
          </span>
          <strong className="font-display text-base font-semibold text-white">Prominence</strong>
        </div>
        <ul className="flex flex-col gap-1">
          {NAV.filter((n) => can(...n.roles)).map((n) => (
            <li key={n.path}>
              <NavLink
                to={`/${n.path}`}
                className={({ isActive }) =>
                  cn(
                    "flex min-h-[42px] items-center gap-3 rounded-[10px] px-3 text-sm",
                    isActive ? "bg-sidebar-active font-semibold text-white" : "font-medium text-sidebar-text hover:bg-burgundy-900 hover:text-white",
                  )
                }
              >
                {n.label}
                {n.path === "inbox" && waiting > 0 && (
                  <span aria-label={`${waiting} waiting for a person`} className="ml-auto rounded-full bg-avatar px-2 py-px text-[11px] font-bold text-avatar-foreground">
                    {waiting}
                  </span>
                )}
              </NavLink>
            </li>
          ))}
        </ul>
        <div className="mt-auto flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-white">
          <span aria-hidden="true" className="flex size-8 items-center justify-center rounded-full bg-burgundy-800 text-xs font-semibold">
            {initials(me?.full_name)}
          </span>
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate text-sm font-medium">{me?.full_name}</span>
            <span className="text-xs capitalize text-sidebar-text">{me?.role}</span>
          </span>
          <button type="button" onClick={logout} className="min-h-9 rounded-lg px-2 text-xs text-sidebar-text underline hover:text-white">
            Sign out
          </button>
        </div>
      </nav>
      <main className="min-w-0 flex-1 px-8 py-7">
        <Outlet />
      </main>
    </div>
  );
}
