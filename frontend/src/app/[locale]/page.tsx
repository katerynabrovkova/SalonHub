import { getServerSalonSlug } from "@/lib/tenants/serverSalonSlug";

// Placeholder home page. The salon comes from the request's host
// (getServerSalonSlug; null on the apex / an unrecognized host). Real
// salon-page and apex landing-page content lands in the frontend polish
// stages.
export default async function Home() {
  const slug = await getServerSalonSlug();

  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center">
      <h1 className="text-2xl font-semibold">SalonHub</h1>
      {slug === null ? (
        <p className="text-zinc-600 dark:text-zinc-400">
          Платформа ще в розробці.
        </p>
      ) : (
        <p className="text-zinc-600 dark:text-zinc-400">
          Сторінка салону в розробці.
        </p>
      )}
    </main>
  );
}
