import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import App from '../App';
import { IdentityProvider } from '../identity';

/** Renders the whole app at a path, with the same providers as main.tsx but in memory. */
export function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <IdentityProvider>
        <App />
      </IdentityProvider>
    </MemoryRouter>,
  );
}
