import { useEffect, useState } from "react";
import { Navigate, useParams } from "react-router-dom";
import { api } from "../api";
import { ErrorBox, Loading } from "../components/ui";

export default function BundleRedirect() {
  const { id } = useParams();
  const [target, setTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.bundle(Number(id)).then(
      (b) => setTarget(`/tiang/${b.pole_id}#bundel-${b.id}`),
      (e: Error) => setError(e.message),
    );
  }, [id]);
  if (error) return <ErrorBox message={error} />;
  if (target) return <Navigate to={target} replace />;
  return <Loading />;
}
