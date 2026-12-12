import axios from 'axios';
import { getApiBaseUrl } from './wsUrl';

const apiRoot = getApiBaseUrl();

export const apiClient = axios.create({
  baseURL: `${apiRoot}/api/website-traker`,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const trackingApi = axios.create({
  baseURL: `${apiRoot}/api/tracking`,
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});
