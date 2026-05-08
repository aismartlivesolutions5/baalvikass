import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Phone, ArrowRight, Shield } from "lucide-react";
import { AuthService } from "@/services";
import { toast } from "sonner";

export default function Login() {
  const [phone, setPhone]     = useState("");
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  const handleLogin = async () => {
    if (phone.length < 10) return;
    setLoading(true);

    try {
      const session = await AuthService.login(phone);
      toast.success(`Welcome, ${session.full_name}!`);
      // Role-based redirect — worker → /dashboard, cdpo/supervisor → /cdpo
      navigate(AuthService.getHomeRoute(), { replace: true });
    } catch (error: any) {
      toast.error(error.message || "Login failed. Check your phone number.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-background flex flex-col">
      <div className="bg-primary text-primary-foreground px-6 pt-12 pb-16 text-center">
        <div className="w-20 h-20 bg-primary-foreground/20 rounded-2xl flex items-center justify-center mx-auto mb-4">
          <Shield className="w-10 h-10 text-primary-foreground" />
        </div>
        <h1 className="text-3xl font-bold mb-2">Baal Vikas</h1>
        <p className="text-primary-foreground/80 text-lg">Child Development Screening</p>
      </div>

      <div className="flex-1 bg-card rounded-t-3xl -mt-6 px-6 pt-8">
        <div className="max-w-sm mx-auto animate-fade-in">
          <h2 className="text-2xl font-bold text-foreground mb-2">Welcome Back</h2>
          <p className="text-muted-foreground mb-8">Enter your registered phone number</p>

          <div className="space-y-4">
            <div className="relative">
              <Phone className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
              <Input
                type="tel"
                placeholder="Enter phone number"
                value={phone}
                onChange={e => setPhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
                className="pl-12 h-14 text-lg"
                maxLength={10}
                onKeyDown={e => e.key === "Enter" && phone.length >= 10 && handleLogin()}
              />
            </div>

            <Button
              onClick={handleLogin}
              disabled={phone.length < 10 || loading}
              fullWidth
              size="lg"
              className="gap-2"
            >
              {loading ? "Signing in..." : "Sign In"}
              <ArrowRight className="w-5 h-5" />
            </Button>
          </div>

          {/* Demo numbers */}
          <div className="mt-6 p-4 bg-muted rounded-xl">
            <p className="text-xs font-semibold text-muted-foreground mb-2">Demo numbers:</p>
            <div className="space-y-1 text-xs text-muted-foreground font-mono">
              <p>Worker:     9000000001</p>
              <p>CDPO:       9000000010</p>
              <p>Supervisor: 9000000020</p>
            </div>
          </div>
        </div>
      </div>

      <div className="bg-card px-6 py-4 text-center">
        <p className="text-xs text-muted-foreground">
          Government of Andhra Pradesh • ICDS Program
        </p>
      </div>
    </div>
  );
}