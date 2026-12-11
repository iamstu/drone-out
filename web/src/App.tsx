import styles from "./App.module.css";

export function App() {
  return (
    <main className={styles.shell}>
      <header className={styles.header}>
        <h1>Drone Out</h1>
        <p className={styles.subtitle}>
          Fort Collins recreational drone launch spots — scaffold ready (M0).
        </p>
      </header>
      <section className={styles.placeholder}>
        <p>Map and spot scoring UI arrive in Milestones M4–M6.</p>
      </section>
    </main>
  );
}
