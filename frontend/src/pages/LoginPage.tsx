import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { useNavigate } from "react-router-dom";
import { CheckCircle2, Lock, ShieldCheck, Store } from "lucide-react";
import { apiClient, getApiErrorMessage } from "@/services/api";
import { useAuthStore } from "@/stores/authStore";
import type { TokenResponse } from "@/types/api";
import { Button, Card, CardContent, FormField, Input } from "@/components/ui/primitives";

const loginSchema = z.object({
  email: z.string().email("Enter a valid work email"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

export function LoginPage() {
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const navigate = useNavigate();
  const setSession = useAuthStore((s) => s.setSession);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginFormValues) => {
    setErrorMsg(null);
    try {
      const res = await apiClient.post<TokenResponse>("/auth/login", values);
      setSession({
        accessToken: res.data.access_token,
        refreshToken: res.data.refresh_token,
        user: res.data.user,
      });
      navigate("/");
    } catch (err) {
      setErrorMsg(getApiErrorMessage(err));
    }
  };

  return (
    <div className="flex min-h-screen bg-[#101C32]">
      {/* Left Brand Panel (Desktop) */}
      <div className="hidden flex-col justify-between bg-[#0B1424] p-10 text-white lg:flex lg:w-[44%]">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#087F5B]">
            <Store className="h-5 w-5 text-white" />
          </div>
          <div>
            <p className="text-base font-semibold tracking-tight">FreshMart ERP</p>
            <p className="text-xs text-slate-400">Enterprise Retail Operations</p>
          </div>
        </div>

        <div className="space-y-6">
          <h2 className="text-2xl font-semibold leading-snug text-white">
            Centralized control across all four supermarket branches.
          </h2>
          <div className="space-y-3 text-sm text-slate-300">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#087F5B]" />
              <span>Independent per-branch catalogs, SKUs, and tax-aware pricing</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#087F5B]" />
              <span>Immutable inventory ledger & real-time billing webhook sync</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#087F5B]" />
              <span>Equivalence-validated inter-branch transfers & FEFO expiry</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck className="h-4 w-4 text-[#087F5B]" />
          <span>Role-based & branch-isolated access · Argon2id + JWT rotation</span>
        </div>
      </div>

      {/* Right Sign-In Card */}
      <div className="flex flex-1 items-center justify-center bg-[#F4F6F9] p-4 sm:p-8">
        <Card className="w-full max-w-md border-slate-200 shadow-lg">
          <CardContent className="p-6 sm:p-8">
            <div className="mb-6 flex items-center gap-3 lg:hidden">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#087F5B] text-white">
                <Store className="h-5 w-5" />
              </div>
              <div>
                <h1 className="text-lg font-bold text-[#172B45]">FreshMart ERP</h1>
                <p className="text-xs text-slate-500">Multi-Branch Inventory Portal</p>
              </div>
            </div>

            <div className="mb-6">
              <h2 className="text-lg font-semibold text-[#172B45]">Sign in to your account</h2>
              <p className="mt-1 text-xs text-slate-500">
                Use your assigned work email and password to access your branch workspace.
              </p>
            </div>

            {errorMsg && (
              <div
                className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700"
                role="alert"
              >
                {errorMsg}
              </div>
            )}

            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
              <FormField label="Work Email" error={errors.email?.message} required>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="manager@freshmart.com"
                  {...register("email")}
                />
              </FormField>

              <FormField label="Password" error={errors.password?.message} required>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  {...register("password")}
                />
              </FormField>

              <Button type="submit" disabled={isSubmitting} className="w-full h-10">
                <Lock className="h-4 w-4" />
                {isSubmitting ? "Signing in..." : "Sign In Securely"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
