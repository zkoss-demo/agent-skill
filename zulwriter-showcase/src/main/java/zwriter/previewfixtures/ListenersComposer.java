package zwriter.previewfixtures;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;

/**
 * Composer for {@code preview-fixtures/listeners-mvc.zul}, the {@code --listeners} fixture.
 * {@code #save} exists on the page and {@code #ghost} does not, so the listing must wire the
 * first and report the second as a selector that matches nothing.
 */
public class ListenersComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;

    @Listen("onClick = #save")
    public void save() {
    }

    @Listen("onClick = #ghost")
    public void ghost() {
    }
}
