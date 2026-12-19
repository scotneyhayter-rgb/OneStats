import { lazy, Suspense } from "react";
import { LoadingState } from "./components/states/States";
import { BackendDown, Login, Setup } from "./features/auth/Auth";
import { ChangePassword } from "./features/auth/ChangePassword";
import { useAuth } from "./lib/auth";

// The whole signed-in app (providers + every feature route) is a separate chunk, so the
// unauthenticated login/setup/backend-down screens load almost no JavaScript.
const AuthedApp = lazy(() => import("./AuthedApp"));

function FullScreen({ label }: { label: string }) {
  return (
    <div className="flex h-screen w-screen items-center justify-center bg-background">
      <LoadingState label={label} />
    </div>
  );
}

export default function App() {
  const { user, loading, backendError, setupRequired } = useAuth();

  if (loading) return <FullScreen label="Starting OneStats..." />;
  if (backendError) return <BackendDown message={backendError} />;
  if (!user && setupRequired) return <Setup />;
  if (!user) return <Login />;
  if (user.must_change_password) return <ChangePassword />;   // forced first-login change
  return (
    <Suspense fallback={<FullScreen label="Loading OneStats..." />}>
      <AuthedApp />
    </Suspense>
  );
}
