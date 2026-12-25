import http from 'k6/http';
import {check} from 'k6';
export const options={
  vus:Number(__ENV.VUS||4),duration:__ENV.DURATION||'15s',
  summaryTrendStats:['avg','min','med','p(50)','p(95)','p(99)','max'],
  thresholds:{http_req_failed:['rate<0.01']}
};
export default function(){
  const res=http.get('http://nginx/api/search/search?category=PC');
  check(res,{'商品あり':r=>r.status===200 && r.json().length>0});
}
