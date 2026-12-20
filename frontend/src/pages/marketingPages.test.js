import { act } from 'react-dom/test-utils';
import { createRoot } from 'react-dom/client';
import { MemoryRouter } from 'react-router-dom';
import LuminexaHomePage from './LuminexaHomePage';
import PricingPage from './PricingPage';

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
  const div = document.createElement('div');
  document.body.appendChild(div);
  const root = createRoot(div);
  act(() => { root.render(<MemoryRouter>{el}</MemoryRouter>); });
  return div;
}

test('home renders with pricing', () => {
  const div = renderPage(<LuminexaHomePage />);
  expect(div.textContent).toContain('Starter');
  expect(div.querySelector('a[href="/alternatives/"]')).not.toBeNull();
});
test('pricing page renders', () => {
  const div = renderPage(<PricingPage />);
  expect(div.textContent).toContain('Pro');
});
