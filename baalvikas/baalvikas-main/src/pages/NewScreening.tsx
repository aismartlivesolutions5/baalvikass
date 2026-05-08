import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { ChildCard } from "@/components/domain/ChildCard";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Search, Users, Plus } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import type { Child } from "@/types/frontend.types";

export default function NewScreening() {
  const navigate = useNavigate();
  const [children, setChildren] = useState<Child[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [showRegistrationForm, setShowRegistrationForm] = useState(false);
  const [registering, setRegistering] = useState(false);

  // Form state
  const [formData, setFormData] = useState({
    name: "",
    age: "",
    gender: "Male",
    parentName: "",
    phoneNumber: "",
    address: "",
  });

  // Get center_id from localStorage (set during login)
  const centerId = localStorage.getItem("center_id") || "";

  useEffect(() => {
    loadChildren();
  }, []);

  const loadChildren = async () => {
    try {
      setLoading(true);
      const data = await ChildrenService.getChildren();
      setChildren(data);
    } catch (error: any) {
      toast.error("Failed to load children");
    } finally {
      setLoading(false);
    }
  };

  const filteredChildren = children.filter((child) =>
    child.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleInputChange = (field: string, value: string) => {
    setFormData((prev) => ({ ...prev, [field]: value }));
  };

  const validateForm = () => {
    if (!formData.name.trim()) {
      toast.error("Please enter child's name");
      return false;
    }
    const age = parseInt(formData.age);
    if (!age || age < 1 || age > 72) {  // Changed from 36
      toast.error("Age must be between 1-72 months");
      return false;
    }
    if (!formData.parentName.trim()) {
      toast.error("Please enter parent/guardian name");
      return false;
    }
    if (!formData.phoneNumber.trim() || formData.phoneNumber.length !== 10) {
      toast.error("Please enter valid 10-digit phone number");
      return false;
    }
    if (!formData.address.trim()) {
      toast.error("Please enter address");
      return false;
    }
    return true;
  };

  const handleRegisterAndContinue = async () => {
    if (!validateForm()) return;

    if (!centerId) {
      toast.error("Center ID not found. Please login again.");
      return;
    }

    const awcCode = Number(centerId);
    if (!Number.isInteger(awcCode) || awcCode <= 0) {
      toast.error("Invalid center code. Please login again.");
      return;
    }

    try {
      setRegistering(true);

      // Call API to create child
      const response = await ChildrenService.createChild({
        full_name: formData.name,
        age_months: parseInt(formData.age),
        gender: formData.gender === "Male" ? "M" : "F",
        parent_name: formData.parentName,
        parent_phone: formData.phoneNumber,
        address: formData.address,
        awc_code: awcCode,
        center_id: centerId, // Backward-compat for older backend versions
      });

      toast.success("Child registered successfully!");

      // Store child data for screening flow
      sessionStorage.setItem("screeningChildId", response.id);
      sessionStorage.setItem("screeningChildName", response.full_name);
      sessionStorage.setItem("screeningChildAge", response.age_months.toString());

      // Route based on age: 0-18m → infant checklist, 19m+ → video pipeline
      if (response.age_months <= 18) {
        navigate("/screening/infant", {
          state: {
            childId: response.id,
            ageMonths: response.age_months,
          },
        });
      } else {
        navigate("/screening/video-options");
      }
    } catch (error: any) {
      console.error("Registration error:", error);
      toast.error(error.message || "Failed to register child");
    } finally {
      setRegistering(false);
    }
  };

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

  // Registration Form View
  if (showRegistrationForm) {
    return (
      <div className="min-h-screen bg-background pb-24">
        <PageHeader 
          title="New Screening" 
          showBack 
          onBack={() => setShowRegistrationForm(false)}
        />

        <div className="px-4 mt-6 max-w-2xl mx-auto">
          <div className="space-y-6">
            {/* Child's Name */}
            <div>
              <Label htmlFor="name">Child's Name *</Label>
              <Input
                id="name"
                type="text"
                placeholder="Enter child's full name"
                value={formData.name}
                onChange={(e) => handleInputChange("name", e.target.value)}
                className="mt-2"
              />
            </div>

            {/* Age */}
            <div>
              <Label htmlFor="age">Age *</Label>
              <Input
                id="age"
                type="number"
                placeholder="44"
                value={formData.age}
                onChange={(e) => handleInputChange("age", e.target.value)}
                className="mt-2"
              />
              <p className="text-xs text-muted-foreground mt-1">
                Enter age in months (1-72 months = 1 month - 6 years)
              </p>
            </div>

            {/* Gender */}
            <div>
              <Label>Gender *</Label>
              <div className="grid grid-cols-2 gap-3 mt-2">
                <Button
                  type="button"
                  variant={formData.gender === "Male" ? "default" : "outline"}
                  className="w-full"
                  onClick={() => handleInputChange("gender", "Male")}
                >
                  Male
                </Button>
                <Button
                  type="button"
                  variant={formData.gender === "Female" ? "default" : "outline"}
                  className="w-full"
                  onClick={() => handleInputChange("gender", "Female")}
                >
                  Female
                </Button>
              </div>
            </div>

            {/* Parent/Guardian Name */}
            <div>
              <Label htmlFor="parentName">Parent/Guardian Name *</Label>
              <Input
                id="parentName"
                type="text"
                placeholder="Enter parent or guardian name"
                value={formData.parentName}
                onChange={(e) => handleInputChange("parentName", e.target.value)}
                className="mt-2"
              />
            </div>

            {/* Phone Number */}
            <div>
              <Label htmlFor="phoneNumber">Phone Number *</Label>
              <Input
                id="phoneNumber"
                type="tel"
                placeholder="Enter 10-digit phone number"
                value={formData.phoneNumber}
                onChange={(e) => handleInputChange("phoneNumber", e.target.value)}
                maxLength={10}
                className="mt-2"
              />
            </div>

            {/* Address */}
            <div>
              <Label htmlFor="address">Address *</Label>
              <Textarea
                id="address"
                placeholder="Enter complete address"
                value={formData.address}
                onChange={(e) => handleInputChange("address", e.target.value)}
                className="mt-2 min-h-[80px]"
              />
            </div>

            {/* Continue Button */}
            <Button
              onClick={handleRegisterAndContinue}
              disabled={registering}
              className="w-full h-12 text-base font-semibold"
            >
              {registering ? (
                <>
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                  Registering...
                </>
              ) : (
                <>Continue to Video {"->"}</>
              )}
            </Button>
          </div>
        </div>
      </div>
    );
  }

  // Child Selection View
  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Select Child" showBack />

      <div className="px-4 mt-4">
        {/* Search Bar */}
        <div className="relative mb-4">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
          <Input
            type="text"
            placeholder="Search children..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-12 h-12"
          />
        </div>

        {/* Register New Child Button */}
        <Button
          onClick={() => setShowRegistrationForm(true)}
          variant="outline"
          className="w-full mb-4 h-12 border-2 border-dashed"
        >
          <Plus className="w-5 h-5 mr-2" />
          Register New Child
        </Button>

        {/* Children List */}
        {filteredChildren.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No children found"
            description={
              searchQuery
                ? "Try a different search term"
                : "No children registered yet. Click above to register."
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
                onClick={() => {
                  if (!child.id) {
                    toast.error("Child ID missing. Please refresh and try again.");
                    return;
                  }
                  // Store child data for screening
                  sessionStorage.setItem("screeningChildId", child.id);
                  sessionStorage.setItem("screeningChildName", child.name);
                  // Use ageMonths for API contract (age in months), not formatted display age.
                  sessionStorage.setItem("screeningChildAge", child.ageMonths.toString());
                  // Route based on age: 0-18m → infant checklist, 19m+ → video pipeline
                  if (child.ageMonths <= 18) {
                    navigate("/screening/infant", {
                      state: {
                        childId: child.id,
                        ageMonths: child.ageMonths,
                      },
                    });
                  } else {
                    navigate("/screening/video-options");
                  }
                }}
              />
            ))}
          </div>
        )}
      </div>

      <BottomNav />
    </div>
  );
}
