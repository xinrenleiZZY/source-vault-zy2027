export default function ModulePlaceholder({
  eyebrow,
  title,
  description,
}: {
  eyebrow: string;
  title: string;
  description: string;
}) {
  return (
    <div className="page">
      <section className="page-hero">
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        <p>{description}</p>
      </section>
      <section className="card">
        <strong>功能预留</strong>
        <p className="muted">
          该入口已纳入人事系统信息架构，具体业务将在对应阶段启用。
        </p>
      </section>
    </div>
  );
}
