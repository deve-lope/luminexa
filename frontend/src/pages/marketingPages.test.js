import { act } from 'react-dom/test-utils';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import LuminexaHomePage from './LuminexaHomePage';

jest.mock('framer-motion', () => {
  const actual = jest.requireActual('framer-motion');
  const value = { get: () => 0, set() {}, on: () => () => {}, onChange: () => () => {} };
  return { ...actual, useScroll: () => ({ scrollYProgress: value }), useTransform: () => 0 };
});

beforeAll(() => {
  global.IS_REACT_ACT_ENVIRONMENT = true;
  window.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} takeRecords() { return []; } };
  window.scrollTo = () => {};
  window.matchMedia = window.matchMedia || (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }));
});

function renderPage(el) {
  const view = document.createElement('div');
  document.body.appendChild(view);
  const root = createRoot(view);
  // react-dom's act is required here: this test renders through createRoot directly.
  // eslint-disable-next-line testing-library/no-unnecessary-act
  act(() => { root.render(<MemoryRouter>{el}</MemoryRouter>); });
  return view;
}

test('home renders with pricing', () => {
  const view = renderPage(<LuminexaHomePage />);
  expect(view.textContent).toContain('Starter');
  expect(view.querySelector('a[href="/alternatives/"]')).not.toBeNull();
});
