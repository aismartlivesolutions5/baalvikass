import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { ChildCard } from "@/components/domain/ChildCard";
import { ChevronRight, ClipboardList } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import type { Child } from "@/types/frontend.types";

export default function ScreeningHistory() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [children, setChildren] = useState<Child[]>([]);

  useEffect(() => {
    loadHistory();
  }, []);

  const loadHistory = async () => {
    try {
      setLoading(true);
      const [recent] = await Promise.all([
        ChildrenService.getRecentlyScreened(),
      ]);

      setChildren(recent);
    } catch (error: any) {
      console.error("Failed to load screening history:", error);
      toast.error("Failed to load screening history");
    } finally {
      setLoading(false);
    }
  };

  const historyList = useMemo(() => {
    const withScreenings = children.filter((child) => child.lastScreening);
    return withScreenings.sort((a, b) => {
      const aTime = new Date(a.lastScreening || 0).getTime();
      const bTime = new Date(b.lastScreening || 0).getTime();
      return bTime - aTime;
    });
  }, [children]);

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading screening history...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Screening History" showBack />

      <div className="px-4 mt-4 space-y-6">
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold text-foreground">
              Recent Screenings
            </h2>
            <button
              onClick={() => navigate("/history")}
              className="text-sm text-primary font-medium flex items-center gap-1"
            >
              View All <ChevronRight className="w-4 h-4" />
            </button>
          </div>
          {historyList.length === 0 ? (
            <EmptyState
              icon={ClipboardList}
              title="No screening history"
              description="No children have been screened in the last 7 days."
            />
          ) : (
            <div className="space-y-3 stagger-children">
              {historyList.map((child) => (
                <ChildCard
                  key={child.id}
                  id={child.id}
                  name={child.name}
                  age={child.age}
                  gender={child.gender}
                  lastScreening={child.lastScreening}
                  riskLevel={child.riskLevel}
                  score={child.lastScore}
                  onClick={() => navigate(`/children/${child.id}`)}
                />
              ))}
            </div>
          )}
        </div>
      </div>

      <BottomNav />
    </div>
  );
}
