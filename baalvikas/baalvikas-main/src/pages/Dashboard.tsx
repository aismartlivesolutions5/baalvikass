import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BottomNav } from "@/components/layout/BottomNav";
import { StatCard } from "@/components/domain/StatCard";
import { ChildCard } from "@/components/domain/ChildCard";
import { Button } from "@/components/ui/button";
import { Users, Video, AlertTriangle, CheckCircle, ClipboardList, ChevronRight, Bell } from "lucide-react";
import { ChildrenService, FollowUpService } from "@/services";
import { getWorkerName, getCenterName } from "@/lib/auth";
import { toast } from "sonner";
import type { Child } from "@/types/frontend.types";

export default function Dashboard() {
  const navigate = useNavigate();
  
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({
    totalChildren: 0,
    screenedThisMonth: 0,
    highRiskCount: 0,
    followUpsDue: 0,
  });
  const [needsAttention, setNeedsAttention] = useState<Child[]>([]);
  const [recentScreenings, setRecentScreenings] = useState<Child[]>([]);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      setLoading(true);

      // Load data in parallel
      const [childStats, followUpStats, needsAttentionChildren, recent] = await Promise.all([
        ChildrenService.getChildrenStats(),
        FollowUpService.getFollowUpStats(),
        ChildrenService.getChildrenByRisk(["high", "medium"]),
        ChildrenService.getRecentlyScreened(),
      ]);

      setStats({
        totalChildren: childStats.total,
        screenedThisMonth: childStats.screenedThisMonth,
        highRiskCount: childStats.highRisk,
        followUpsDue: followUpStats.pending,
      });

      setNeedsAttention(needsAttentionChildren.slice(0, 2));
      setRecentScreenings(recent.slice(0, 2));
    } catch (error: any) {
      console.error("Failed to load dashboard:", error);
      toast.error("Failed to load dashboard data");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      {/* Header */}
      <header className="bg-primary text-primary-foreground px-4 pt-6 pb-8">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="text-primary-foreground/70 text-sm">Namaste,</p>
            <h1 className="text-xl font-bold">{getWorkerName() || "Worker"}</h1>
          </div>
          <button 
            onClick={() => navigate("/notifications")} 
            className="w-10 h-10 rounded-full bg-primary-foreground/20 flex items-center justify-center relative"
          >
            <Bell className="w-5 h-5" />
            {stats.followUpsDue > 0 && (
              <span className="absolute -top-1 -right-1 w-5 h-5 bg-danger rounded-full text-xs flex items-center justify-center font-bold">
                {stats.followUpsDue > 9 ? "9+" : stats.followUpsDue}
              </span>
            )}
          </button>
        </div>
        <p className="text-primary-foreground/80 text-sm">
          {getCenterName() || "Anganwadi Centre"}
        </p>
      </header>

      {/* Quick Action */}
      <div className="px-4 -mt-4 my-[10px]">
        <Button 
          onClick={() => navigate("/screening/new")} 
          variant="action" 
          fullWidth 
          className="shadow-lg gap-3"
        >
          <Video className="w-6 h-6" />
          Start New Screening
        </Button>
      </div>

      {/* Stats Grid */}
      <div className="px-4 mt-6">
        <h2 className="text-lg font-semibold text-foreground mb-3">Overview</h2>
        <div className="grid grid-cols-2 gap-3 stagger-children">
          <StatCard 
            icon={Users} 
            label="Total Children" 
            value={stats.totalChildren} 
            variant="primary" 
            onClick={() => navigate("/children")} 
          />
          <StatCard 
            icon={CheckCircle} 
            label="Screened This Month" 
            value={stats.screenedThisMonth} 
            variant="success" 
          />
          <StatCard 
            icon={AlertTriangle} 
            label="High Risk" 
            value={stats.highRiskCount} 
            variant="danger" 
            onClick={() => navigate("/children?risk=high")} 
          />
          <StatCard 
            icon={ClipboardList} 
            label="Follow-ups Due" 
            value={stats.followUpsDue} 
            variant="warning" 
            onClick={() => navigate("/followups")} 
          />
        </div>
      </div>

      {/* Needs Attention */}
      {needsAttention.length > 0 && (
        <div className="px-4 mt-6">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold text-foreground">
              Needs Attention
            </h2>
            <button 
              onClick={() => navigate("/children?risk=high,medium")} 
              className="text-sm text-primary font-medium flex items-center gap-1"
            >
              View All <ChevronRight className="w-4 h-4" />
            </button>
          </div>
          <div className="space-y-3 stagger-children">
            {needsAttention.map(child => (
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
        </div>
      )}

      {/* Recent Screenings */}
      <div className="px-4 mt-6">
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
        <div className="space-y-3 stagger-children">
          {recentScreenings.map(child => (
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
      </div>

      <BottomNav />
    </div>
  );
}