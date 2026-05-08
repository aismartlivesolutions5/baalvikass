import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { ChildCard } from "@/components/domain/ChildCard";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Search, Users } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import type { Child } from "@/types/frontend.types";

type FilterKey = "all" | "screened" | "not_screened" | "high_risk";

export default function ChildrenList() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [children, setChildren] = useState<Child[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");

  // Read ?risk= param from URL (e.g. navigating from dashboard "High Risk" card)
  const riskParam = searchParams.get("risk");
  const initialFilter: FilterKey =
    riskParam === "high" ? "high_risk" :
    riskParam === "high,medium" ? "high_risk" :
    riskParam === "screened" ? "screened" :
    riskParam === "not_screened" ? "not_screened" : "all";
  const [activeFilter, setActiveFilter] = useState<FilterKey>(initialFilter);

  useEffect(() => {
    loadChildren();
  }, []);

  const loadChildren = async () => {
    try {
      setLoading(true);
      const data = await ChildrenService.getChildrenWithLastScreening();
      setChildren(data);
    } catch (error: any) {
      console.error("Failed to load children:", error);
      toast.error("Failed to load children");
    } finally {
      setLoading(false);
    }
  };

  const filteredChildren = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    let result = children;

    if (activeFilter === "screened") {
      result = result.filter((child) => child.lastScreening);
    } else if (activeFilter === "not_screened") {
      result = result.filter((child) => !child.lastScreening);
    } else if (activeFilter === "high_risk") {
      result = result.filter((child) => child.riskLevel === "high");
    }

    if (!query) return result;
    return result.filter((child) =>
      child.name.toLowerCase().includes(query)
    );
  }, [children, searchQuery, activeFilter]);

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading children...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader
        title="Children"
        subtitle={`${children.length} registered`}
      />

      <div className="px-4 mt-4">
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
          <Input
            type="text"
            placeholder="Search by name..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-12 h-12"
          />
        </div>
      </div>

      <div className="px-4 mt-3">
        <div className="flex flex-wrap gap-2">
          {[
            { key: "all", label: "All" },
            { key: "screened", label: "Screened" },
            { key: "not_screened", label: "Not Screened" },
            { key: "high_risk", label: "High Risk" },
          ].map((filter) => (
            <button
              key={filter.key}
              onClick={() => setActiveFilter(filter.key as FilterKey)}
              className={[
                "px-4 py-2 rounded-full text-sm font-medium transition-colors",
                activeFilter === filter.key
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:bg-muted/80",
              ].join(" ")}
            >
              {filter.label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-4 mt-6">
        {filteredChildren.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No children found"
            description={
              searchQuery
                ? "Try a different search term"
                : "No children registered yet"
            }
          />
        ) : (
          <div className="space-y-3">
            {filteredChildren.map((child) => (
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

      <BottomNav />
    </div>
  );
}