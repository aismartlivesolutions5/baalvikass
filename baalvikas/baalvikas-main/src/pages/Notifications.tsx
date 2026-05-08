import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Bell, AlertCircle, CheckCircle, Info, Clock } from "lucide-react";
import { ChildrenService } from "@/services";
import { getCenterId } from "@/lib/auth";
import api from "@/services/api";

interface Notification {
  id: string;
  type: "alert" | "success" | "info" | "reminder";
  title: string;
  message: string;
  time: string;
  read: boolean;
  link?: string;
}

function timeAgo(isoDate: string): string {
  const now = new Date();
  const then = new Date(isoDate);
  const diffMs = now.getTime() - then.getTime();
  const diffMins = Math.floor(diffMs / 60000);
  const diffHours = Math.floor(diffMins / 60);
  const diffDays = Math.floor(diffHours / 24);
  if (diffMins < 60) return `${diffMins} minute${diffMins !== 1 ? "s" : ""} ago`;
  if (diffHours < 24) return `${diffHours} hour${diffHours !== 1 ? "s" : ""} ago`;
  return `${diffDays} day${diffDays !== 1 ? "s" : ""} ago`;
}

export default function Notifications() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadNotifications();
  }, []);

  const loadNotifications = async () => {
    try {
      setLoading(true);
      const built: Notification[] = [];

      // ── Source 1: High risk children from latest screenings ──
      const children = await ChildrenService.getChildrenWithLastScreening();
      const highRisk = children.filter((c) => c.riskLevel === "high");
      for (const child of highRisk) {
        built.push({
          id: `high-${child.id}`,
          type: "alert",
          title: "High Risk Child Detected",
          message: `${child.name} requires immediate attention`,
          time: child.lastScreening ? timeAgo(new Date(child.lastScreening).toISOString()) : "Recently",
          read: false,
          link: `/children/${child.id}`,
        });
      }

      // ── Source 2: Pending follow-ups ──
      const centerId = getCenterId();
      if (centerId) {
        try {
          const followupRes = await api.get<{ followups: any[] }>(
            `/api/followups/?center_id=${centerId}`
          );
          const followups = followupRes.followups || (followupRes as any) || [];
          const pending = Array.isArray(followups)
            ? followups.filter((f: any) => !f.followup_completed)
            : [];

          if (pending.length > 0) {
            // One summary notification for all pending followups
            const overdue = pending.filter((f: any) => {
              const d = new Date(f.screened_at);
              return (Date.now() - d.getTime()) > 14 * 24 * 60 * 60 * 1000;
            });

            built.push({
              id: "followup-summary",
              type: overdue.length > 0 ? "alert" : "reminder",
              title: overdue.length > 0 ? "Overdue Follow-ups" : "Follow-up Reminder",
              message: overdue.length > 0
                ? `${overdue.length} follow-up${overdue.length > 1 ? "s are" : " is"} overdue`
                : `${pending.length} follow-up${pending.length > 1 ? "s are" : " is"} pending this week`,
              time: "Today",
              read: false,
              link: "/followups",
            });
          }

          // Individual recent follow-up completions (completed in last 24h)
          const recentCompleted = Array.isArray(followups)
            ? followups.filter((f: any) => {
                if (!f.followup_completed) return false;
                const d = new Date(f.screened_at);
                return (Date.now() - d.getTime()) < 7 * 24 * 60 * 60 * 1000;
              })
            : [];

          for (const f of recentCompleted.slice(0, 3)) {
            built.push({
              id: `done-${f.id}`,
              type: "success",
              title: "Follow-up Completed",
              message: `${f.child_name || "Child"}'s follow-up was marked complete`,
              time: timeAgo(f.screened_at),
              read: true,
              link: `/children/${f.child_id}`,
            });
          }
        } catch (e) {
          console.warn("Could not load followups for notifications", e);
        }
      }

      // ── Source 3: Recent screenings (last 24h) ──
      const recentScreened = children.filter((c) => {
        if (!c.lastScreening) return false;
        const d = new Date(c.lastScreening);
        return (Date.now() - d.getTime()) < 24 * 60 * 60 * 1000;
      });

      for (const child of recentScreened.slice(0, 3)) {
        if (child.riskLevel !== "high") {
          built.push({
            id: `screened-${child.id}`,
            type: "success",
            title: "Screening Completed",
            message: `${child.name}'s screening was completed successfully`,
            time: timeAgo(new Date(child.lastScreening!).toISOString()),
            read: true,
            link: `/children/${child.id}`,
          });
        }
      }

      // Sort: unread first, then by most recent
      built.sort((a, b) => {
        if (a.read !== b.read) return a.read ? 1 : -1;
        return 0;
      });

      setNotifications(built);
    } catch (e) {
      console.error("Failed to load notifications", e);
    } finally {
      setLoading(false);
    }
  };

  const getIcon = (type: string) => {
    switch (type) {
      case "alert":   return <AlertCircle className="w-5 h-5 text-red-500 shrink-0" />;
      case "success": return <CheckCircle className="w-5 h-5 text-green-500 shrink-0" />;
      case "reminder":return <Clock className="w-5 h-5 text-amber-500 shrink-0" />;
      default:        return <Info className="w-5 h-5 text-blue-500 shrink-0" />;
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-12 h-12 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">Loading notifications...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Notifications" showBack />

      <div className="px-4 mt-4">
        {notifications.length === 0 ? (
          <EmptyState
            icon={Bell}
            title="No notifications"
            description="You're all caught up!"
          />
        ) : (
          <div className="space-y-3">
            {notifications.map((n) => (
              <Card
                key={n.id}
                className={`cursor-pointer transition-opacity ${n.read ? "opacity-60" : ""}`}
                onClick={() => n.link && navigate(n.link)}
              >
                <CardContent className="p-4">
                  <div className="flex items-start gap-3">
                    {getIcon(n.type)}
                    <div className="flex-1 min-w-0">
                      <div className="flex items-start justify-between mb-1">
                        <h3 className="font-semibold text-sm">{n.title}</h3>
                        {!n.read && (
                          <Badge variant="default" className="ml-2 shrink-0">New</Badge>
                        )}
                      </div>
                      <p className="text-sm text-muted-foreground mb-1">{n.message}</p>
                      <p className="text-xs text-muted-foreground">{n.time}</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>

      <BottomNav />
    </div>
  );
}