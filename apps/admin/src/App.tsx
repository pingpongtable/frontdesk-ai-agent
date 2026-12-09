import { Card } from "@workspace/ui";
import { NavLink, Navigate, Route, Routes } from "react-router";
import { routes, type AdminRoute } from "./routes";

function Placeholder({ route }: { route: AdminRoute }) {
  return (
    <section>
      <h1 className="mb-4 text-2xl font-semibold text-gray-900">{route.label}</h1>
      <Card>
        <p className="text-gray-600">{route.description}</p>
        <p className="mt-2 text-sm text-gray-400">Not built yet.</p>
      </Card>
    </section>
  );
}

export function App() {
  return (
    <div className="flex min-h-screen bg-gray-50">
      <aside className="w-60 shrink-0 bg-sidebar text-burgundy-50">
        <div className="px-5 py-6 text-lg font-semibold">AI Agent Admin</div>
        <nav aria-label="Main">
          <ul>
            {routes.map((r) => (
              <li key={r.path}>
                <NavLink
                  to={`/${r.path}`}
                  className={({ isActive }) =>
                    `block px-5 py-2 text-sm hover:bg-burgundy-800 ${isActive ? "bg-burgundy-700 font-medium text-white" : ""}`
                  }
                >
                  {r.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <main className="flex-1 p-8">
        <Routes>
          <Route index element={<Navigate to="/inbox" replace />} />
          {routes.map((r) => (
            <Route key={r.path} path={r.path} element={<Placeholder route={r} />} />
          ))}
          <Route path="*" element={<p>Page not found.</p>} />
        </Routes>
      </main>
    </div>
  );
}
