import { useMutation, useQuery } from "@tanstack/react-query";
import { Button } from "@workspace/ui";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import { useBotName } from "../useBotName";
import { useAuth } from "../auth";
import { ErrorNote, TextInput } from "../components/ui";

export function Login() {
  const { login } = useAuth();
  const bot = useBotName();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const installed = useQuery({
    queryKey: ["installed"],
    queryFn: async () => {
      try {
        await api.get("/api/widget/config");
        return true;
      } catch (e) {
        if (e instanceof ApiError && e.status === 409) return false;
        throw e;
      }
    },
    retry: false,
  });
  const [setup, setSetup] = useState({ business: "Prominence Hospital", timezone: "Asia/Singapore", name: "" });
  const createOwner = useMutation({
    mutationFn: () =>
      api.post("/api/setup", {
        workspace: { name: setup.business, timezone: setup.timezone },
        owner: { email, full_name: setup.name, password },
      }),
    onSuccess: () => login(email, password),
  });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (installed.data === false) {
      createOwner.mutate();
      return;
    }
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? "That email and password don't match. Try again." : String(err));
    }
  }

  const firstRun = installed.data === false;
  return (
    <div className="grid min-h-screen bg-surface lg:grid-cols-2">
      <section className="hidden flex-col justify-between bg-sidebar p-12 text-white lg:flex">
        <strong className="font-display text-lg">Prominence Hospital</strong>
        <div className="max-w-md">
          <h2 className="font-display text-4xl font-semibold leading-tight">Help every patient book, prepare and pay, in their own language.</h2>
          <p className="mt-4 text-sidebar-text">
            {installed.data ? bot : "The assistant"} answers from Prominence&apos;s own guides. It never gives a diagnosis, and when it isn&apos;t sure it brings in the patient service team.
          </p>
        </div>
        <p className="text-xs text-sidebar-text">Fictional demo hospital · built on the open-source agent (MIT)</p>
      </section>
      <section className="flex items-center justify-center p-8">
        <form onSubmit={onSubmit} className="flex w-full max-w-sm flex-col gap-4" aria-labelledby="login-title">
          <h1 id="login-title" className="font-display text-3xl font-semibold text-ink">
            {firstRun ? "Create the owner account" : "Sign in"}
          </h1>
          <p className="text-sm text-muted">
            {firstRun ? "First time running this install: the first account you create becomes the owner." : "Use the email your workspace owner invited."}
          </p>
          {firstRun && (
            <>
              <TextInput label="Business name" value={setup.business} onChange={(e) => setSetup({ ...setup, business: e.target.value })} required />
              <TextInput label="Your name" value={setup.name} onChange={(e) => setSetup({ ...setup, name: e.target.value })} required />
            </>
          )}
          <TextInput label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <TextInput
            label="Password"
            type="password"
            autoComplete={firstRun ? "new-password" : "current-password"}
            minLength={firstRun ? 8 : undefined}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
          <ErrorNote error={error ?? createOwner.error} />
          <Button type="submit" className="min-h-11" disabled={createOwner.isPending}>
            {firstRun ? "Create owner and sign in" : "Sign in"}
          </Button>
        </form>
      </section>
    </div>
  );
}
