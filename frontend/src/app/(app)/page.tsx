export default function DashboardPage() {
  return (
    <section className="space-y-4">
      <h1 className="text-2xl font-semibold">TOP 10 potencjalnych problemów legislacyjnych</h1>
      <div className="rounded-lg border border-dashed border-slate-300 bg-white p-10 text-center">
        <p className="font-medium">Brak analiz</p>
        <p className="mt-1 text-sm text-slate-500">
          Ranking pojawi się po pobraniu aktów prawnych i uruchomieniu pierwszej analizy.
        </p>
      </div>
    </section>
  );
}
