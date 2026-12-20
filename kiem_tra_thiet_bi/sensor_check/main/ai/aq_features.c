#include "aq_features.h"
#include <math.h>
#include <stdlib.h>
static int cmp_float(const void *a,const void *b){float x=*(const float*)a,y=*(const float*)b;return (x>y)-(x<y);}
static float med(float *x,int n){qsort(x,n,sizeof(float),cmp_float);return n%2?x[n/2]:(x[n/2-1]+x[n/2])*.5f;}
static float clip(float x,float lo,float hi){return fminf(hi,fmaxf(lo,x));}
static bool valid(const float r[80][6]){for(int i=0;i<80;i++)for(int j=0;j<6;j++)if(!isfinite(r[i][j]))return false;return true;}
bool aq_features_ae(const float r[80][6],float out[60]){
  if(!valid(r))return false;
  const float scales[6]={.35f,.35f,.35f,120.f,.8f,4.f};
  float scratch[60];
  for(int k=0;k<10;k++)for(int v=0;v<6;v++){
    int j=70+k;
    for(int n=0;n<60;n++){float x=r[j-69+n][v];scratch[n]=v<3?log1pf(fmaxf(0.f,x)):x;}
    float base=med(scratch,60),x=r[j][v];
    if(v<3)x=log1pf(fmaxf(0.f,x));
    out[k*6+v]=clip((x-base)/scales[v],-8.f,8.f);
  }
  return true;
}
static double mean(const float r[80][6],int start,int count,int v){double s=0;for(int i=start;i<start+count;i++)s+=r[i][v];return s/count;}
static float sd15(const float r[80][6],int v){double m=mean(r,65,15,v),s=0;for(int i=65;i<80;i++){double d=r[i][v]-m;s+=d*d;}return (float)sqrt(s/14.);}
bool aq_features_rca(const float r[80][6],float o[21]){
  if(!valid(r))return false;
  float a[60],b[60],now25[3],now10[3];
  for(int i=0;i<45;i++){a[i]=r[20+i][1];b[i]=r[20+i][2];}
  float base25=fmaxf(med(a,45),1),base10=fmaxf(med(b,45),1);
  for(int i=0;i<3;i++){now25[i]=r[77+i][1];now10[i]=r[77+i][2];}
  float p25=med(now25,3),p10=med(now10,3);
  o[0]=p25/base25;o[1]=p10/base10;o[2]=p25/fmaxf(p10,1);
  double slope=0;for(int i=0;i<15;i++)slope+=(double)(i-7)*(double)r[65+i][3];o[3]=(float)(slope/280.);
  o[4]=(float)(mean(r,77,3,4)-mean(r,55,10,4));o[5]=(float)(mean(r,77,3,5)-mean(r,55,10,5));
  for(int v=0;v<6;v++)o[6+v]=r[79][v];
  int pos=12,lags[3]={5,15,30};for(int v=1;v<=3;v+=2)for(int k=0;k<3;k++)o[pos++]=r[79][v]-r[79-lags[k]][v];
  o[18]=sd15(r,4);o[19]=sd15(r,5);o[20]=sd15(r,1);return true;
}
uint32_t aq_fast_check(const float x[6],bool pms,bool scd,float previous_temp,float dt,const aq_thresholds_t *c){
  uint32_t t=0;if(!c)return 0;
  if(pms){if(isfinite(x[1])&&x[1]>=c->pm25_high)t|=AQ_PM25;if(isfinite(x[2])&&x[2]>=c->pm10_high)t|=AQ_PM10;}
  if(scd){if(isfinite(x[3])&&x[3]>=c->co2_high)t|=AQ_CO2;if(isfinite(x[4])&&x[4]>=c->temp_high)t|=AQ_TEMP;
    if(isfinite(x[4])&&isfinite(previous_temp)&&dt>0&&(x[4]-previous_temp)*60.f/dt>=c->temp_rise_per_min)t|=AQ_TEMP_RISE;}
  return t;
}
