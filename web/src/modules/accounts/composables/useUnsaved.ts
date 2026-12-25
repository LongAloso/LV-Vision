import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router';
import { session } from '../../../core/auth/session';
import { confirmDanger } from '../../../core/feedback';

/** Asks before unsaved changes are lost to another page, or to another item of the same list (`key` in the address). */
export function useUnsaved(dirty: () => boolean, key: string): void {
  const mayGo = () => !dirty() || !session.token
    || confirmDanger({ title: 'Bỏ các thay đổi chưa lưu?', body: 'Những gì bạn vừa sửa ở đây sẽ mất.', action: 'Bỏ thay đổi' });
  onBeforeRouteLeave(mayGo);
  onBeforeRouteUpdate((to, from) => to.query[key] === from.query[key] || mayGo());
}
