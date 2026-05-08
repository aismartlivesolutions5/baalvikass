import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { ClipboardList, Clock, CheckCircle, AlertCircle } from "lucide-react";
import { FollowUpService } from "@/services";
import { toast } from "sonner";
import type { FollowUp } from "@/types/frontend.types";

export default function Followups() {
  const navigate = useNavigate();
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<"all" | "pending" | "overdue">("pending");

  useEffect(() => {
    loadFollowUps();
  }, [activeTab]);

  const loadFollowUps = async () => {
    try {
      setLoading(true);
      
      let data: FollowUp[];
      if (activeTab === "pending") {
        data = await FollowUpService.getPendingFollowUps();
      } else if (activeTab === "overdue") {
        data = await FollowUpService.getOverdueFollowUps();
      } else {
        data = await FollowUpService.getFollowUps();
      }
      
      setFollowUps(data);
    } catch (error: any) {
      console.error("Failed to load follow-ups:", error);
      toast.error("Failed to load follow-ups");
    } finally {
      setLoading(false);
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case "completed":
        return "bg-green-100 text-green-800";
      case "overdue":
        return "bg-red-100 text-red-800";
      default:
        return "bg-yellow-100 text-yellow-800";
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case "completed":
        return <CheckCircle className="w-4 h-4" />;
      case "overdue":
        return <AlertCircle className="w-4 h-4" />;
      default:
        return <Clock className="w-4 h-4" />;
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading follow-ups...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Follow-ups" />

      <div className="px-4 mt-4">
        <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as any)}>
          <TabsList className="w-full grid grid-cols-3">
            <TabsTrigger value="pending">Pending</TabsTrigger>
            <TabsTrigger value="overdue">Overdue</TabsTrigger>
            <TabsTrigger value="all">All</TabsTrigger>
          </TabsList>

          <TabsContent value={activeTab} className="mt-4">
            {followUps.length === 0 ? (
              <EmptyState
                icon={ClipboardList}
                title="No follow-ups"
                description={
                  activeTab === "pending"
                    ? "No pending follow-ups"
                    : activeTab === "overdue"
                    ? "No overdue follow-ups"
                    : "No follow-ups found"
                }
              />
            ) : (
              <div className="space-y-3">
                {followUps.map((followUp) => (
                  <Card
                    key={followUp.id}
                    className="cursor-pointer hover:shadow-md transition-shadow"
                    onClick={() => navigate(`/children/${followUp.childId}`)}
                  >
                    <CardContent className="p-4">
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1">
                          <h3 className="font-semibold text-foreground">
                            {followUp.childName}
                          </h3>
                          <p className="text-sm text-muted-foreground">
                            Due: {followUp.dueDate}
                          </p>
                        </div>
                        <Badge
                          className={`${getStatusColor(followUp.status)} flex items-center gap-1`}
                        >
                          {getStatusIcon(followUp.status)}
                          {followUp.status}
                        </Badge>
                      </div>
                      <p className="text-sm text-muted-foreground">{followUp.reason}</p>
                      {followUp.notes && (
                        <p className="text-sm mt-2 p-2 bg-muted rounded">
                          {followUp.notes}
                        </p>
                      )}
                    </CardContent>
                  </Card>
                ))}
              </div>
            )}
          </TabsContent>
        </Tabs>
      </div>

      <BottomNav />
    </div>
  );
}
