import { errorMessages } from '../lib/errors.js';

export function ErrorList({ messages }) {
  if (!messages || messages.length === 0) return null;
  return (
    <ul role="alert">
      {messages.map((message, index) => (
        <li key={`${index}:${message}`}>{message}</li>
      ))}
    </ul>
  );
}

export function FieldError({ messages }) {
  if (!messages || messages.length === 0) return null;
  return (
    <span className="field-error" role="alert">
      {messages.join(' ')}
    </span>
  );
}

export function Notice({ children }) {
  if (!children) return null;
  return <p role="status">{children}</p>;
}

export function LoadState({ loading, error, onRetry, empty, emptyText, children }) {
  if (loading) return <p>Loading...</p>;
  if (error) {
    return (
      <div role="alert">
        {errorMessages(error).map((message, index) => (
          <p key={index}>{message}</p>
        ))}
        {onRetry && (
          <button type="button" className="btn-secondary" onClick={onRetry}>
            Try again
          </button>
        )}
      </div>
    );
  }
  if (empty) return <p className="meta">{emptyText || 'Nothing to show.'}</p>;
  return children;
}
