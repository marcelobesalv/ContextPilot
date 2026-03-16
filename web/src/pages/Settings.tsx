import { useEffect, useState } from "react";
import { Loader2, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { getSettings, updateSetting } from "@/lib/api";
import { useToast } from "@/components/ui/use-toast";

interface SettingField {
  key: string;
  label: string;
  description: string;
  type: "text" | "password" | "number";
  placeholder?: string;
}

const FIELDS: SettingField[] = [
  {
    key: "anthropic_api_key",
    label: "Anthropic API Key",
    description:
      "Your Claude API key for AI-powered relevance scoring. Leave blank to use offline heuristics.",
    type: "password",
    placeholder: "sk-ant-...",
  },
  {
    key: "default_model",
    label: "Default Model",
    description: "Claude model to use for scoring.",
    type: "text",
    placeholder: "claude-sonnet-4-20250514",
  },
  {
    key: "default_token_budget",
    label: "Default Token Budget",
    description: "Default maximum tokens per context bundle.",
    type: "number",
    placeholder: "32000",
  },
];

/**
 * Settings page for managing API keys, default model, and other preferences.
 * All values are persisted server-side via the Settings API.
 */
export default function Settings() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState<Record<string, boolean>>({});
  const { toast } = useToast();

  useEffect(() => {
    const load = async () => {
      try {
        const data = await getSettings();
        const mapped: Record<string, string> = {};
        for (const [k, v] of Object.entries(data.settings)) {
          mapped[k] = v ?? "";
        }
        setValues(mapped);
      } catch (err) {
        toast({
          title: "Failed to load settings",
          description: err instanceof Error ? err.message : "Unknown error",
          variant: "destructive",
        });
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [toast]);

  const handleSave = async (key: string) => {
    setSaving((s) => ({ ...s, [key]: true }));
    try {
      await updateSetting(key, values[key] || null);
      toast({ title: "Saved", description: `${key} updated successfully.` });
    } catch (err) {
      toast({
        title: "Save failed",
        description: err instanceof Error ? err.message : "Unknown error",
        variant: "destructive",
      });
    } finally {
      setSaving((s) => ({ ...s, [key]: false }));
    }
  };

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center gap-2 text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading settings…
      </div>
    );
  }

  return (
    <div className="p-6 max-w-2xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Configure your ContextPilot preferences. Settings are stored server-side.
        </p>
      </div>

      <Separator />

      <section className="space-y-6">
        <h2 className="text-lg font-medium">AI Configuration</h2>

        {FIELDS.map((field) => (
          <div key={field.key} className="space-y-2">
            <Label htmlFor={field.key}>{field.label}</Label>
            <p className="text-xs text-muted-foreground">{field.description}</p>
            <div className="flex gap-2">
              <Input
                id={field.key}
                type={field.type}
                placeholder={field.placeholder}
                value={values[field.key] ?? ""}
                onChange={(e) =>
                  setValues((v) => ({ ...v, [field.key]: e.target.value }))
                }
                className="flex-1"
              />
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleSave(field.key)}
                disabled={saving[field.key]}
              >
                {saving[field.key] ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <>
                    <Save className="mr-1.5 h-4 w-4" />
                    Save
                  </>
                )}
              </Button>
            </div>
          </div>
        ))}
      </section>

      <Separator />

      <section className="space-y-3">
        <h2 className="text-lg font-medium">About</h2>
        <div className="rounded-md bg-muted p-4 text-sm space-y-1">
          <p>
            <span className="font-medium">ContextPilot</span> — AI-powered codebase context manager
          </p>
          <p className="text-muted-foreground">
            Open-source · MIT License ·{" "}
            <a
              href="https://github.com/your-org/contextpilot"
              target="_blank"
              rel="noopener noreferrer"
              className="underline hover:text-foreground"
            >
              GitHub
            </a>
          </p>
        </div>
      </section>
    </div>
  );
}
