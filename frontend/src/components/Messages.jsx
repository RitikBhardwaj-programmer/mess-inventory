export function ErrorList({ messages }) {
  if (!messages || messages.length === 0) return null;
  return (
    <ul role="alert">
      {messages.map((message) => (
        <li key={message}>{message}</li>
      ))}
    </ul>
  );
}

export function Notice({ children }) {
  if (!children) return null;
  return <p role="status">{children}</p>;
}
